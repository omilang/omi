import src.var.flags as runtime_flags

from src.error.message.rt import RTError
from src.nodes.ops.binop import BinOpNode
from src.nodes.types.number import NumberNode
from src.nodes.types.subscript import SubscriptAssignNode
from src.nodes.variables.access import VarAccessNode
from src.nodes.variables.assign import VarAssignNode
from src.run.runtime import RTResult
from src.run.typecheck import check_type
from src.tokens import Token
from src.values.types.boolean import Boolean
from src.values.types.dict import Dict
from src.values.types.list import List
from src.values.types.number import Number, Int, Float
from src.values.types.string import String
from src.var.token import (
    TT_INT,
    TT_MUL,
    TT_DIV,
    TT_MOD,
    TT_PLUS,
    TT_PLUSPLUS,
    TT_MINUS,
    TT_MINUSMINUS,
    TT_POW,
    TT_KEYWORD,
    TT_EE,
    TT_NE,
    TT_LT,
    TT_GT,
    TT_LTE,
    TT_GTE,
)


class InterpreterCoreMixin:
    def _build_incdec_assign_node(self, target_node, op_tok):
        op_type = TT_PLUS if op_tok.type == TT_PLUSPLUS else TT_MINUS
        bin_op_tok = Token(op_type, pos_start=op_tok.pos_start, pos_end=op_tok.pos_end)
        one_tok = Token(TT_INT, 1, pos_start=op_tok.pos_start, pos_end=op_tok.pos_end)
        value_node = BinOpNode(target_node, bin_op_tok, NumberNode(one_tok))

        if isinstance(target_node, VarAccessNode):
            return VarAssignNode(target_node.var_name_tok, value_node, None, is_reassign=True)

        return SubscriptAssignNode(target_node, value_node, target_node.pos_start, value_node.pos_end)

    def _push_defer_scope(self, context):
        if not hasattr(context, "defer_scopes"):
            context.defer_scopes = []
        context.defer_scopes.append([])

    def _register_defer_expr(self, context, expr_node):
        if not hasattr(context, "defer_scopes"):
            context.defer_scopes = []
        if len(context.defer_scopes) == 0:
            context.defer_scopes.append([])
        context.defer_scopes[-1].append(expr_node)

    def _run_defer_scope(self, context):
        if not hasattr(context, "defer_scopes") or len(context.defer_scopes) == 0:
            return RTResult().success(Number.null)

        deferred_nodes = context.defer_scopes.pop()

        for deferred_node in reversed(deferred_nodes):
            deferred_res = self.visit(deferred_node, context)
            if deferred_res.signal == "exception" and deferred_res.exception_data is not None:
                return RTResult().register_exception(deferred_res.exception_data)
            if deferred_res.error:
                return RTResult().failure(deferred_res.error)

        return RTResult().success(Number.null)

    def _finalize_scope_result(self, context, body_result):
        cleanup_result = self._run_defer_scope(context)
        if cleanup_result.should_return():
            return cleanup_result
        return body_result

    def visit(self, node, context):
        method_name = f"visit_{type(node).__name__}"
        method = getattr(self, method_name, self.no_visit_method)
        return method(node, context)

    def no_visit_method(self, node, context):
        raise Exception(f"No visit_{type(node).__name__} method defined")

    def visit_NumberNode(self, node, context):
        from src.var.token import TT_INT as _TT_INT

        if node.tok.type == _TT_INT:
            val = Int(node.tok.value)
        else:
            val = Float(node.tok.value)
        return RTResult().success(
            val.set_context(context).set_pos(node.pos_start, node.pos_end)
        )

    def visit_StringNode(self, node, context):
        return RTResult().success(
            String(node.tok.value).set_context(context).set_pos(node.pos_start, node.pos_end)
        )

    def visit_ListNode(self, node, context):
        res = RTResult()
        elements = []

        for element_node in node.element_nodes:
            elements.append(res.register(self.visit(element_node, context)))
            if res.should_return():
                return res

        return res.success(
            List(elements).set_context(context).set_pos(node.pos_start, node.pos_end)
        )

    def visit_BlockNode(self, node, context):
        res = RTResult()
        elements = []
        self._push_defer_scope(context)

        for element_node in node.element_nodes:
            elements.append(res.register(self.visit(element_node, context)))
            if res.should_return():
                return self._finalize_scope_result(context, res)

        success_res = res.success(
            List(elements).set_context(context).set_pos(node.pos_start, node.pos_end)
        )
        return self._finalize_scope_result(context, success_res)

    def visit_DictNode(self, node, context):
        res = RTResult()
        entries = {}

        for key_node, value_node in node.pair_nodes:
            key_val = res.register(self.visit(key_node, context))
            if res.should_return():
                return res

            if not isinstance(key_val, String):
                return res.failure(RTError(
                    key_node.pos_start,
                    key_node.pos_end,
                    "Dict keys must be strings",
                    context,
                ))

            value_val = res.register(self.visit(value_node, context))
            if res.should_return():
                return res

            entries[key_val.value] = value_val

        return res.success(
            Dict(entries).set_context(context).set_pos(node.pos_start, node.pos_end)
        )

    def visit_VarAccessNode(self, node, context):
        res = RTResult()
        var_name = node.var_name_tok.value
        value = context.symbol_table.get(var_name)

        if not value:
            return res.failure(RTError(
                node.pos_start,
                node.pos_end,
                f"'{var_name}' is not defined",
                context,
            ))

        from src.values.types.void import Uninitialized

        if isinstance(value, Uninitialized):
            return res.failure(RTError(
                node.pos_start,
                node.pos_end,
                f"Variable '{var_name}' has no value assigned",
                context,
            ))

        value = value.copy().set_pos(node.pos_start, node.pos_end).set_context(context)
        return res.success(value)

    def visit_VarAssignNode(self, node, context):
        res = RTResult()
        var_name = node.var_name_tok.value
        from src.values.types.void import Uninitialized
        from src.values.types.list import List
        from src.nodes.types.typeannotation import TypeAnnotationNode

        if node.value_node is None:
            if node.type_annotation is None:
                return res.failure(RTError(
                    node.pos_start,
                    node.pos_end,
                    f"Variable '{var_name}' must have either a type annotation or a value",
                    context,
                ))
            if "void" in node.type_annotation.type_parts:
                return res.failure(RTError(
                    node.pos_start,
                    node.pos_end,
                    "Cannot use 'void' as a variable type",
                    context,
                ))
            uninit = Uninitialized(var_name, node.type_annotation)
            context.symbol_table.set(var_name, uninit)
            return res.success(uninit)

        value = res.register(self.visit(node.value_node, context))
        if res.should_return():
            return res

        if node.is_reassign:
            existing = context.symbol_table.get(var_name)
            if existing is None:
                return res.failure(RTError(
                    node.pos_start,
                    node.pos_end,
                    f"'{var_name}' is not defined",
                    context,
                ))

            if hasattr(existing, "is_const") and existing.is_const:
                return res.failure(RTError(
                    node.pos_start,
                    node.pos_end,
                    f"Cannot reassign constant '{var_name}'",
                    context,
                ))

            ann = None
            if isinstance(existing, Uninitialized) and existing.annotation is not None:
                ann = existing.annotation
            elif hasattr(existing, "type_annotation") and existing.type_annotation is not None:
                ann = existing.type_annotation

            if ann is not None:
                if "void" in ann.type_parts:
                    return res.failure(RTError(
                        node.pos_start,
                        node.pos_end,
                        "Cannot assign a value to a 'void'-typed variable",
                        context,
                    ))
                err = check_type(value, ann, context, node.pos_start, node.pos_end)
                if err:
                    return res.failure(err)
                if isinstance(value, List):
                    if ann.array_elem_types is not None:
                        value.elem_annotation = TypeAnnotationNode(
                            ann.array_elem_types, ann.pos_start, ann.pos_end
                        )
                    if ann.max_size is not None:
                        value.max_size = ann.max_size

                from src.values.types.dict import Dict
                from src.nodes.types.typeannotation import DictTypeAnnotation

                if isinstance(value, Dict):
                    if not isinstance(ann, DictTypeAnnotation) and hasattr(ann, "type_parts") and ann.type_parts:
                        type_name = ann.type_parts[0]
                        if "<" in type_name:
                            type_name = type_name[:type_name.index("<")]
                        value.type_name = type_name

                value.set_annotation(ann)
            context.symbol_table.set(var_name, value)
            return res.success(value)

        if "types" not in runtime_flags.disabled_features and node.type_annotation is None:
            return res.failure(RTError(
                node.pos_start,
                node.pos_end,
                f"Variable '{var_name}' has no type annotation. Use @off types to disable.",
                context,
            ))

        if node.type_annotation:
            ann = node.type_annotation
            if "void" in ann.type_parts:
                return res.failure(RTError(
                    node.pos_start,
                    node.pos_end,
                    "Cannot use 'void' as a variable type",
                    context,
                ))
            err = check_type(value, ann, context, node.pos_start, node.pos_end)
            if err:
                return res.failure(err)
            if isinstance(value, List):
                if ann.array_elem_types is not None:
                    value.elem_annotation = TypeAnnotationNode(
                        ann.array_elem_types, ann.pos_start, ann.pos_end
                    )
                if ann.max_size is not None:
                    value.max_size = ann.max_size

            from src.values.types.dict import Dict
            from src.nodes.types.typeannotation import DictTypeAnnotation

            if isinstance(value, Dict):
                if not isinstance(ann, DictTypeAnnotation) and hasattr(ann, "type_parts") and ann.type_parts:
                    type_name = ann.type_parts[0]
                    if "<" in type_name:
                        type_name = type_name[:type_name.index("<")]
                    value.type_name = type_name

            value.set_annotation(ann)
        if node.is_const:
            value.is_const = True
        context.symbol_table.set(var_name, value)
        return res.success(value)

    def _subscript_value(self, container, index, pos_start, pos_end, context):
        if isinstance(container, Dict):
            if not isinstance(index, String):
                return None, RTError(
                    pos_start,
                    pos_end,
                    f"Dict key must be a string, got {type(index).__name__.lower()}",
                    context,
                )
            value, error = container.get_member(index.value)
            if error:
                return None, RTError(
                    pos_start,
                    pos_end,
                    f"Key '{index.value}' not found in dict",
                    context,
                )
            return value, None

        if isinstance(container, String):
            if not isinstance(index, Int):
                return None, RTError(
                    pos_start,
                    pos_end,
                    f"String index must be an integer, got {type(index).__name__.lower()}",
                    context,
                )
            try:
                return String(container.value[index.value]), None
            except IndexError:
                return None, RTError(
                    pos_start,
                    pos_end,
                    f"String index {index.value} out of range (length {len(container.value)})",
                    context,
                )

        if isinstance(container, List):
            if not isinstance(index, Int):
                return None, RTError(
                    pos_start,
                    pos_end,
                    f"List index must be an integer, got {type(index).__name__.lower()}",
                    context,
                )
            try:
                return container.elements[index.value], None
            except IndexError:
                return None, RTError(
                    pos_start,
                    pos_end,
                    f"List index {index.value} out of range (length {len(container.elements)})",
                    context,
                )

        return None, RTError(
            pos_start,
            pos_end,
            "Subscript access '[]' is only supported for dicts, lists and strings",
            context,
        )

    def _slice_bound(self, node, context, res, name):
        if node is None:
            return None, None
        value = res.register(self.visit(node, context))
        if res.should_return():
            return None, res
        if not isinstance(value, Int):
            return None, res.failure(RTError(
                node.pos_start,
                node.pos_end,
                f"Slice {name} must be an integer, got {type(value).__name__.lower()}",
                context,
            ))
        return value.value, None

    def _slice_value(self, container, slice_node, pos_start, pos_end, context, res):
        start, failure = self._slice_bound(slice_node.start_node, context, res, "start")
        if failure:
            return None, failure
        end, failure = self._slice_bound(slice_node.end_node, context, res, "end")
        if failure:
            return None, failure

        if isinstance(container, List):
            return List(container.elements[start:end], container.elem_annotation).set_context(context), None

        if isinstance(container, String):
            return String(container.value[start:end]).set_context(context), None

        return None, res.failure(RTError(
            pos_start,
            pos_end,
            "Slice access '[start:end]' is only supported for lists and strings",
            context,
        ))

    def _resolve_subscript_target(self, node, context, res):
        from src.nodes.types.subscript import DictSubscriptNode
        from src.nodes.types.subscript import SliceNode
        from src.nodes.variables.access import VarAccessNode
        from src.values.types.void import Uninitialized

        if isinstance(node.base_node, VarAccessNode):
            var_name = node.base_node.var_name_tok.value
            base = context.symbol_table.get(var_name)
            if base is None:
                return None, None, res.failure(RTError(
                    node.base_node.pos_start,
                    node.base_node.pos_end,
                    f"'{var_name}' is not defined",
                    context,
                ))
            if isinstance(base, Uninitialized):
                return None, None, res.failure(RTError(
                    node.base_node.pos_start,
                    node.base_node.pos_end,
                    f"Variable '{var_name}' has no value assigned",
                    context,
                ))
            if hasattr(base, "is_const") and base.is_const:
                return None, None, res.failure(RTError(
                    node.pos_start,
                    node.pos_end,
                    f"Cannot modify constant '{var_name}'",
                    context,
                ))
            container = base
        elif isinstance(node.base_node, DictSubscriptNode):
            parent, parent_index, failure = self._resolve_subscript_target(node.base_node, context, res)
            if failure:
                return None, None, failure
            container, error = self._subscript_value(
                parent,
                parent_index,
                node.base_node.pos_start,
                node.base_node.pos_end,
                context,
            )
            if error:
                return None, None, res.failure(error)
        else:
            return None, None, res.failure(RTError(
                node.base_node.pos_start,
                node.base_node.pos_end,
                "Subscript assignment target must start from a variable",
                context,
            ))

        if isinstance(node.index_node, SliceNode):
            return None, None, res.failure(RTError(
                node.pos_start,
                node.pos_end,
                "Slice assignment is not supported",
                context,
            ))

        index = res.register(self.visit(node.index_node, context))
        if res.should_return():
            return None, None, res
        return container, index, None

    def _validate_container_after_subscript_set(self, container, value, context, node):
        if isinstance(container, List):
            err = container._check_elem(value)
            if err:
                return err

        ann = getattr(container, "type_annotation", None)
        if ann is not None:
            return check_type(container, ann, context, node.pos_start, node.pos_end)
        return None

    def visit_SubscriptAssignNode(self, node, context):
        res = RTResult()
        container, index, failure = self._resolve_subscript_target(node.target_node, context, res)
        if failure:
            return failure
        if res.should_return():
            return res

        value = res.register(self.visit(node.value_node, context))
        if res.should_return():
            return res

        if isinstance(container, Dict):
            if not isinstance(index, String):
                return res.failure(RTError(
                    node.target_node.pos_start,
                    node.target_node.pos_end,
                    f"Dict key must be a string, got {type(index).__name__.lower()}",
                    context,
                ))
            had_key = index.value in container.entries
            old_value = container.entries.get(index.value)
            container.entries[index.value] = value
            err = self._validate_container_after_subscript_set(container, value, context, node)
            if err:
                if had_key:
                    container.entries[index.value] = old_value
                else:
                    del container.entries[index.value]
                return res.failure(err)
            return res.success(value)

        if isinstance(container, List):
            if not isinstance(index, Int):
                return res.failure(RTError(
                    node.target_node.pos_start,
                    node.target_node.pos_end,
                    f"List index must be an integer, got {type(index).__name__.lower()}",
                    context,
                ))
            try:
                old_value = container.elements[index.value]
                container.elements[index.value] = value
            except IndexError:
                return res.failure(RTError(
                    node.target_node.pos_start,
                    node.target_node.pos_end,
                    f"List index {index.value} out of range (length {len(container.elements)})",
                    context,
                ))
            err = self._validate_container_after_subscript_set(container, value, context, node)
            if err:
                container.elements[index.value] = old_value
                return res.failure(err)
            return res.success(value)

        return res.failure(RTError(
            node.target_node.pos_start,
            node.target_node.pos_end,
            "Subscript assignment '[] =' is only supported for dicts and lists",
            context,
        ))

    def visit_BinOpNode(self, node, context):
        res = RTResult()
        left = res.register(self.visit(node.left_node, context))
        if res.should_return():
            return res
        if node.op_tok.matches(TT_KEYWORD, "and") and not left.is_true():
            result, error = left.anded_by(Boolean.true.copy().set_context(context))
            if error:
                return res.failure(error)
            return res.success(result.set_pos(node.pos_start, node.pos_end))
        if node.op_tok.matches(TT_KEYWORD, "or") and left.is_true():
            result, error = left.ored_by(Boolean.false.copy().set_context(context))
            if error:
                return res.failure(error)
            return res.success(result.set_pos(node.pos_start, node.pos_end))
        right = res.register(self.visit(node.right_node, context))
        if res.should_return():
            return res

        if node.op_tok.type == TT_PLUS:
            result, error = left.added_to(right)
        elif node.op_tok.type == TT_MINUS:
            result, error = left.subbed_by(right)
        elif node.op_tok.type == TT_MUL:
            result, error = left.multed_by(right)
        elif node.op_tok.type == TT_DIV:
            result, error = left.dived_by(right)
        elif node.op_tok.type == TT_MOD:
            result, error = left.moded_by(right)
        elif node.op_tok.type == TT_POW:
            result, error = left.powed_by(right)
        elif node.op_tok.type == TT_EE:
            result, error = left.get_comparison_eq(right)
        elif node.op_tok.type == TT_NE:
            result, error = left.get_comparison_ne(right)
        elif node.op_tok.type == TT_LT:
            result, error = left.get_comparison_lt(right)
        elif node.op_tok.type == TT_GT:
            result, error = left.get_comparison_gt(right)
        elif node.op_tok.type == TT_LTE:
            result, error = left.get_comparison_lte(right)
        elif node.op_tok.type == TT_GTE:
            result, error = left.get_comparison_gte(right)
        elif node.op_tok.matches(TT_KEYWORD, "in"):
            result, error = self._membership_in(left, right, context)
        elif node.op_tok.matches(TT_KEYWORD, "and"):
            result, error = left.anded_by(right)
        elif node.op_tok.matches(TT_KEYWORD, "or"):
            result, error = left.ored_by(right)

        if error:
            return res.failure(error)
        return res.success(result.set_pos(node.pos_start, node.pos_end))

    def _membership_in(self, item, container, context):
        if isinstance(container, List):
            for element in container.elements:
                if element._equals_value(item):
                    return Boolean.true.copy().set_context(context), None
            return Boolean.false.copy().set_context(context), None

        if isinstance(container, Dict):
            if not isinstance(item, String):
                return None, item.illegal_operation(container, op="in")
            return Boolean(item.value in container.entries).set_context(context), None

        if isinstance(container, String):
            if not isinstance(item, String):
                return None, item.illegal_operation(container, op="in")
            return Boolean(item.value in container.value).set_context(context), None

        return None, item.illegal_operation(container, op="in")

    def visit_UnaryOpNode(self, node, context):
        res = RTResult()
        number = res.register(self.visit(node.node, context))
        if res.should_return():
            return res

        error = None

        if node.op_tok.type == TT_MINUS:
            number, error = number.multed_by(Number(-1))
        elif node.op_tok.matches(TT_KEYWORD, "isnt"):
            number, error = number.notted()
        elif node.op_tok.matches(TT_KEYWORD, "is"):
            number = Boolean(number.is_true()).set_context(number.context)

        if error:
            return res.failure(error)
        return res.success(number.set_pos(node.pos_start, node.pos_end))

    def visit_FStringNode(self, node, context):
        res = RTResult()
        result = ""
        for kind, value in node.parts:
            if kind == "lit":
                result += value
            else:
                val = res.register(self.visit(value, context))
                if res.should_return():
                    return res
                if isinstance(val, String):
                    result += val.value
                else:
                    result += str(val)
        return res.success(
            String(result).set_context(context).set_pos(node.pos_start, node.pos_end)
        )

    def visit_TernaryOpNode(self, node, context):
        res = RTResult()
        cond = res.register(self.visit(node.cond_node, context))
        if res.should_return():
            return res
        if cond.is_true():
            val = res.register(self.visit(node.true_node, context))
        else:
            val = res.register(self.visit(node.false_node, context))
        if res.should_return():
            return res
        return res.success(val.copy().set_pos(node.pos_start, node.pos_end).set_context(context))

    def visit_NullCoalNode(self, node, context):
        res = RTResult()
        from src.values.types.null import Null
        from src.values.types.void import Void

        left = res.register(self.visit(node.left, context))
        if res.should_return():
            return res

        if isinstance(left, (Null, Void)):
            right = res.register(self.visit(node.right, context))
            if res.should_return():
                return res
            return res.success(right.copy().set_pos(node.pos_start, node.pos_end).set_context(context))

        return res.success(left.copy().set_pos(node.pos_start, node.pos_end).set_context(context))

    def visit_DictSubscriptNode(self, node, context):
        from src.nodes.types.subscript import SliceNode

        res = RTResult()

        base = res.register(self.visit(node.base_node, context))
        if res.should_return():
            return res

        if isinstance(node.index_node, SliceNode):
            value, failure = self._slice_value(base, node.index_node, node.pos_start, node.pos_end, context, res)
            if failure:
                return failure
            return res.success(value.copy().set_pos(node.pos_start, node.pos_end).set_context(context))

        index = res.register(self.visit(node.index_node, context))
        if res.should_return():
            return res

        value, error = self._subscript_value(base, index, node.pos_start, node.pos_end, context)
        if error:
            return res.failure(error)
        return res.success(value.copy().set_pos(node.pos_start, node.pos_end).set_context(context))

    def visit_IncDecNode(self, node, context):
        res = RTResult()
        original = res.register(self.visit(node.target_node, context))
        if res.should_return():
            return res

        assign_node = self._build_incdec_assign_node(node.target_node, node.op_tok)
        updated = res.register(self.visit(assign_node, context))
        if res.should_return():
            return res

        if node.is_postfix:
            return res.success(original.copy().set_pos(node.pos_start, node.pos_end).set_context(context))
        return res.success(updated.copy().set_pos(node.pos_start, node.pos_end).set_context(context))
