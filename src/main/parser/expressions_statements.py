from src.error.message.invalidsyntax import InvalidSyntaxError
from src.main.parser.helpers import sub_parse_expr
from src.main.parser.result import ParseResult
from src.nodes.block import BlockNode
from src.nodes.control.flow import DeferNode, ThrowNode
from src.nodes.directives.offN import OffDirectiveNode
from src.nodes.directives.setN import SetDirectiveNode
from src.nodes.directives.typealiasN import TypeAliasNode
from src.nodes.directives.useN import UseDirectiveNode
from src.nodes.function.awaitN import AwaitNode
from src.nodes.function.call import CallNode
from src.nodes.function.funcdef import FuncDefNode
from src.nodes.imports.importN import ImportNode
from src.nodes.imports.moduleaccess import ModuleAccessNode
from src.nodes.jump.breakN import BreakNode
from src.nodes.jump.continueN import ContinueNode
from src.nodes.jump.returnN import ReturnNode
from src.nodes.ops.binop import BinOpNode
from src.nodes.ops.incdec import IncDecNode
from src.nodes.ops.nullcoal import NullCoalNode
from src.nodes.ops.ternaryop import TernaryOpNode
from src.nodes.ops.unaryop import UnaryOpNode
from src.nodes.types.dict import DictNode
from src.nodes.types.fstring import FStringNode
from src.nodes.types.list import ListNode
from src.nodes.types.number import NumberNode
from src.nodes.types.string import StringNode
from src.nodes.types.subscript import DictSubscriptNode, SliceNode, SubscriptAssignNode
from src.nodes.variables.access import VarAccessNode
from src.nodes.variables.assign import VarAssignNode
from src.tokens import Token
from src.var.flags import DISABLABLE_FEATURES, VALID_DIRECTIVES
from src.var.parser import COMPARISON_BIN_OPS, LOGICAL_BIN_OPS
from src.var.token import (
    TT_INT,
    TT_FLOAT,
    TT_STRING,
    TT_FSTRING,
    TT_MUL,
    TT_DIV,
    TT_MOD,
    TT_PLUS_EQ,
    TT_MINUS_EQ,
    TT_MUL_EQ,
    TT_DIV_EQ,
    TT_MOD_EQ,
    TT_PLUSPLUS,
    TT_MINUSMINUS,
    TT_POW,
    TT_PLUS,
    TT_MINUS,
    TT_LPAREN,
    TT_RPAREN,
    TT_LSQUARE,
    TT_RSQUARE,
    TT_LBRACE,
    TT_RBRACE,
    TT_KEYWORD,
    TT_IDENTIFIER,
    TT_EQ,
    TT_COMMA,
    TT_ARROW,
    TT_NEWLINE,
    TT_COLON,
    TT_DOT,
    TT_LT,
    TT_AT,
    TT_TILDE,
    TT_NULLCOAL,
    TT_GT,
    TT_E0F,
)

COMPOUND_ASSIGN_OPS = {
    TT_PLUS_EQ: TT_PLUS,
    TT_MINUS_EQ: TT_MINUS,
    TT_MUL_EQ: TT_MUL,
    TT_DIV_EQ: TT_DIV,
    TT_MOD_EQ: TT_MOD,
}

INC_DEC_OPS = (TT_PLUSPLUS, TT_MINUSMINUS)


class ParserExpressionsStatementsMixin:
    def _is_incdec_target(self, node):
        return isinstance(node, (VarAccessNode, DictSubscriptNode))

    def _incdec_target_error(self, op_tok, is_postfix):
        direction = "before" if is_postfix else "after"
        return InvalidSyntaxError(
            op_tok.pos_start,
            op_tok.pos_end,
            f"Expected variable or subscript target {direction} {self.describe_token(op_tok)}",
        )

    def list_expr(self):
        res = ParseResult()
        element_nodes = []
        pos_start = self.current_tok.pos_start.copy()

        if self.current_tok.type != TT_LSQUARE:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected '['",
            ))

        res.register_advancement()
        self.advance()

        self._skip_line_breaks(res)
        if self.current_tok.type == TT_RSQUARE:
            res.register_advancement()
            self.advance()
        else:
            element_nodes.append(res.register(self._parse_continued_expr()))
            if res.error:
                return res

            while self.current_tok.type == TT_COMMA:
                res.register_advancement()
                self.advance()

                element_nodes.append(res.register(self._parse_continued_expr()))
                if res.error:
                    return res

            if self.current_tok.type != TT_RSQUARE:
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start,
                    self.current_tok.pos_end,
                    "Expected ',' or ']'",
                ))

            res.register_advancement()
            self.advance()

        return res.success(ListNode(
            element_nodes,
            pos_start,
            self.current_tok.pos_end.copy(),
        ))

    def dict_expr(self):
        res = ParseResult()
        pair_nodes = []
        pos_start = self.current_tok.pos_start.copy()

        if self.current_tok.type != TT_LBRACE:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected '{'",
            ))

        res.register_advancement()
        self.advance()

        while self.current_tok.type == TT_NEWLINE:
            res.register_advancement()
            self.advance()

        if self.current_tok.type != TT_RBRACE:
            key = res.register(self.expr())
            if res.error:
                return res

            if self.current_tok.type != TT_COLON:
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start,
                    self.current_tok.pos_end,
                    "Expected ':' after dict key",
                ))
            res.register_advancement()
            self.advance()

            value = res.register(self.expr())
            if res.error:
                return res
            pair_nodes.append((key, value))

            while self.current_tok.type == TT_COMMA:
                res.register_advancement()
                self.advance()

                while self.current_tok.type == TT_NEWLINE:
                    res.register_advancement()
                    self.advance()

                if self.current_tok.type == TT_RBRACE:
                    break

                key = res.register(self.expr())
                if res.error:
                    return res

                if self.current_tok.type != TT_COLON:
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected ':' after dict key",
                    ))
                res.register_advancement()
                self.advance()

                value = res.register(self.expr())
                if res.error:
                    return res
                pair_nodes.append((key, value))

            while self.current_tok.type == TT_NEWLINE:
                res.register_advancement()
                self.advance()

            if self.current_tok.type != TT_RBRACE:
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start,
                    self.current_tok.pos_end,
                    "Expected ',' or '}'",
                ))

        res.register_advancement()
        self.advance()

        return res.success(DictNode(
            pair_nodes,
            pos_start,
            self.current_tok.pos_end.copy(),
        ))

    def atom(self):
        res = ParseResult()
        tok = self.current_tok

        if tok.type in (TT_INT, TT_FLOAT):
            res.register_advancement()
            self.advance()
            return res.success(NumberNode(tok))

        if tok.type in TT_STRING:
            res.register_advancement()
            self.advance()
            return res.success(StringNode(tok))

        if tok.type == TT_FSTRING:
            res.register_advancement()
            self.advance()
            return res.success(self.parse_fstring(tok))

        if tok.type == TT_IDENTIFIER:
            res.register_advancement()
            self.advance()
            return res.success(VarAccessNode(tok))

        if tok.type == TT_LPAREN:
            res.register_advancement()
            self.advance()
            expr = res.register(self._parse_continued_expr())
            if res.error:
                return res
            if self.current_tok.type == TT_RPAREN:
                res.register_advancement()
                self.advance()
                return res.success(expr)
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected ')'",
            ))

        if tok.type == TT_LSQUARE:
            list_expr = res.register(self.list_expr())
            if res.error:
                return res
            return res.success(list_expr)

        if tok.type == TT_LBRACE:
            dict_expr = res.register(self.dict_expr())
            if res.error:
                return res
            return res.success(dict_expr)

        if tok.matches(TT_KEYWORD, "if"):
            if_expr = res.register(self.if_expr())
            if res.error:
                return res
            return res.success(if_expr)

        if tok.matches(TT_KEYWORD, "for"):
            for_expr = res.register(self.for_expr())
            if res.error:
                return res
            return res.success(for_expr)

        if tok.matches(TT_KEYWORD, "while"):
            while_expr = res.register(self.while_expr())
            if res.error:
                return res
            return res.success(while_expr)

        if tok.matches(TT_KEYWORD, "func"):
            func_def = res.register(self.func_def())
            if res.error:
                return res
            return res.success(func_def)

        if tok.matches(TT_KEYWORD, "async"):
            pos_start = tok.pos_start.copy()
            res.register_advancement()
            self.advance()
            if not self.current_tok.matches(TT_KEYWORD, "func"):
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start,
                    self.current_tok.pos_end,
                    "Expected 'func' after 'async'",
                ))
            func_def = res.register(self.func_def(is_async=True, pos_start_override=pos_start))
            if res.error:
                return res
            return res.success(func_def)

        return res.failure(InvalidSyntaxError(
            tok.pos_start,
            tok.pos_end,
            f"Unexpected {self.describe_token(tok)}. Expected a value, identifier, '(', '[', '{{', 'if', 'for', 'while', 'func' or 'async func'.",
        ))

    def parse_fstring(self, tok):
        raw = tok.value
        parts = []
        i = 0
        buf = ""
        while i < len(raw):
            if raw[i] == "~" and i + 1 < len(raw):
                if buf:
                    parts.append(("lit", buf))
                    buf = ""
                i += 1
                if raw[i] == "(":
                    depth = 1
                    i += 1
                    expr_buf = ""
                    while i < len(raw) and depth > 0:
                        if raw[i] == "(":
                            depth += 1
                        elif raw[i] == ")":
                            depth -= 1
                            if depth == 0:
                                i += 1
                                break
                        expr_buf += raw[i]
                        i += 1
                    node = sub_parse_expr(expr_buf)
                    if node:
                        parts.append(("expr", node))
                    else:
                        parts.append(("lit", "~(" + expr_buf + ")"))
                elif raw[i].isalpha() or raw[i] == "_":
                    id_buf = ""
                    while i < len(raw) and (raw[i].isalnum() or raw[i] == "_"):
                        id_buf += raw[i]
                        i += 1
                    node = sub_parse_expr(id_buf)
                    if node:
                        parts.append(("expr", node))
                    else:
                        parts.append(("lit", "~" + id_buf))
                else:
                    buf += "~"
            else:
                buf += raw[i]
                i += 1
        if buf:
            parts.append(("lit", buf))
        return FStringNode(parts, tok.pos_start, tok.pos_end)

    def power(self):
        return self.bin_op(self.call, (TT_POW,), self.factor)

    def _peek_is_kwarg(self):
        if self.current_tok.type != TT_IDENTIFIER:
            return False
        next_idx = self.tok_idx + 1
        if next_idx < len(self.tokens):
            return self.tokens[next_idx].type == TT_EQ
        return False

    def call(self):
        res = ParseResult()

        if self.current_tok.matches(TT_KEYWORD, "async"):
            next_is_func = (
                self.tok_idx + 1 < len(self.tokens)
                and self.tokens[self.tok_idx + 1].matches(TT_KEYWORD, "func")
            )
            if next_is_func:
                atom = res.register(self.atom())
                if res.error:
                    return res
                return res.success(atom)

            if self._is_named_async_group():
                async_tok = self.current_tok
                res.register_advancement()
                self.advance()
                group_node = res.register(self.async_group(async_tok.pos_start.copy()))
                if res.error:
                    return res
                return res.success(group_node)

            async_tok = self.current_tok
            res.register_advancement()
            self.advance()

            async_target = res.register(self.call())
            if res.error:
                return res

            if isinstance(async_target, CallNode):
                async_target.is_async = True
                async_target.pos_start = async_tok.pos_start
                return res.success(async_target)

            if self.function_async_depth <= 0:
                return res.failure(InvalidSyntaxError(
                    async_tok.pos_start,
                    async_tok.pos_end,
                    "'async <expr>' is only allowed inside 'async func' when used for awaiting",
                ))

            return res.success(AwaitNode(async_target, async_tok.pos_start.copy(), async_target.pos_end))

        atom = res.register(self.atom())
        if res.error:
            return res

        while self.current_tok.type in (TT_DOT, TT_LSQUARE):
            if self.current_tok.type == TT_DOT:
                res.register_advancement()
                self.advance()

                if self.current_tok.type not in (TT_IDENTIFIER, TT_KEYWORD):
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected identifier after '.'",
                    ))

                attr_tok = self.current_tok
                res.register_advancement()
                self.advance()

                atom = ModuleAccessNode(atom, attr_tok)

            elif self.current_tok.type == TT_LSQUARE:
                pos_start = self.current_tok.pos_start.copy()
                self._mark_layout("attached")
                res.register_advancement()
                self.advance()

                self._skip_line_breaks(res)
                if self.current_tok.type == TT_RSQUARE:
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected subscript index or slice range",
                    ))

                start = None
                if self.current_tok.type != TT_COLON:
                    start = res.register(self._parse_continued_expr())
                    if res.error:
                        return res

                if self.current_tok.type == TT_COLON:
                    self._mark_layout("slice")
                    res.register_advancement()
                    self.advance()

                    self._skip_line_breaks(res)
                    end = None
                    if self.current_tok.type != TT_RSQUARE:
                        end = res.register(self._parse_continued_expr())
                        if res.error:
                            return res
                    index = SliceNode(start, end, pos_start, self.current_tok.pos_start.copy())
                else:
                    index = start

                if self.current_tok.type != TT_RSQUARE:
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected ']' after subscript index",
                    ))

                pos_end = self.current_tok.pos_end.copy()
                res.register_advancement()
                self.advance()

                atom = DictSubscriptNode(atom, index, pos_start, pos_end)

        if self.current_tok.type == TT_LPAREN:
            self._mark_layout("attached")
            res.register_advancement()
            self.advance()
            self._skip_line_breaks(res)
            arg_nodes = []
            kwarg_nodes = {}

            if self.current_tok.type == TT_RPAREN:
                res.register_advancement()
                self.advance()
            else:
                if self._peek_is_kwarg():
                    kw_name = self.current_tok.value
                    res.register_advancement()
                    self.advance()
                    res.register_advancement()
                    self.advance()
                    kw_val = res.register(self._parse_continued_expr())
                    if res.error:
                        return res
                    kwarg_nodes[kw_name] = kw_val
                else:
                    arg_nodes.append(res.register(self._parse_continued_expr()))
                    if res.error:
                        return res

                while self.current_tok.type == TT_COMMA:
                    res.register_advancement()
                    self.advance()

                    self._skip_line_breaks(res)
                    if self._peek_is_kwarg():
                        kw_name = self.current_tok.value
                        res.register_advancement()
                        self.advance()
                        res.register_advancement()
                        self.advance()
                        kw_val = res.register(self._parse_continued_expr())
                        if res.error:
                            return res
                        kwarg_nodes[kw_name] = kw_val
                    elif kwarg_nodes:
                        return res.failure(InvalidSyntaxError(
                            self.current_tok.pos_start,
                            self.current_tok.pos_end,
                            "Positional argument cannot follow keyword argument",
                        ))
                    else:
                        arg_nodes.append(res.register(self._parse_continued_expr()))
                        if res.error:
                            return res

                if self.current_tok.type != TT_RPAREN:
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected ',' or ')'",
                    ))

                res.register_advancement()
                self.advance()
            atom = CallNode(atom, arg_nodes, kwarg_nodes)

        if self.current_tok.type in INC_DEC_OPS:
            op_tok = self.current_tok
            if not self._is_incdec_target(atom):
                return res.failure(self._incdec_target_error(op_tok, True))
            self._mark_layout("postfix")
            res.register_advancement()
            self.advance()
            return res.success(IncDecNode(atom, op_tok, True))

        return res.success(atom)

    def factor(self):
        res = ParseResult()
        tok = self.current_tok

        if tok.type in INC_DEC_OPS:
            self._mark_layout("prefix")
            res.register_advancement()
            self.advance()
            target = res.register(self.call())
            if res.error:
                return res
            if not self._is_incdec_target(target):
                return res.failure(self._incdec_target_error(tok, False))
            return res.success(IncDecNode(target, tok, False))

        if tok.type in (TT_PLUS, TT_MINUS):
            self._mark_layout("prefix")
            res.register_advancement()
            self.advance()
            factor = res.register(self.factor())
            if res.error:
                return res
            return res.success(UnaryOpNode(tok, factor))

        return self.power()

    def term(self):
        return self.bin_op(self.factor, (TT_MUL, TT_DIV, TT_MOD))

    def arith_expr(self):
        return self.bin_op(self.term, (TT_PLUS, TT_MINUS))

    def comp_expr(self):
        res = ParseResult()

        if self.current_tok.matches(TT_KEYWORD, "is") or self.current_tok.matches(TT_KEYWORD, "isnt"):
            op_tok = self.current_tok
            res.register_advancement()
            self.advance()

            node = res.register(self.comp_expr())
            if res.error:
                return res
            return res.success(UnaryOpNode(op_tok, node))

        node = res.register(self.bin_op(self.arith_expr, COMPARISON_BIN_OPS))

        if res.error:
            return res

        return res.success(node)

    def statements(self):
        depth = self.continued_expression_depth
        self.continued_expression_depth = 0
        try:
            return self._parse_statement_lines()
        finally:
            self.continued_expression_depth = depth

    def _block_statements(self):
        start_index = self.tok_idx
        if start_index and self.tokens[start_index - 1].type == TT_NEWLINE:
            start_index -= 1
        result = self.statements()
        if not result.error:
            self._mark_body_layout(start_index)
        return result

    def _parse_statement_lines(self):
        res = ParseResult()
        statements = []
        pos_start = self.current_tok.pos_start.copy()

        while self.current_tok.type == TT_NEWLINE:
            res.register_advancement()
            self.advance()

        statement = res.register(self.statement())
        if res.error:
            return res
        statements.append(statement)

        more_statements = True

        while True:
            newline_count = 0
            while self.current_tok.type == TT_NEWLINE:
                res.register_advancement()
                self.advance()
                newline_count += 1
            if newline_count == 0:
                more_statements = False

            if not more_statements:
                break
            checkpoint = len(self.layout or ())
            statement = res.try_register(self.statement())
            if not statement:
                self._restore_layout(checkpoint)
                self.reverse(res.to_reverse_count)
                more_statements = False
                continue
            statements.append(statement)

        return res.success(BlockNode(
            statements,
            pos_start,
            self.current_tok.pos_end.copy(),
        ))

    def statement(self):
        res = ParseResult()
        pos_start = self.current_tok.pos_start.copy()

        if self.is_test_mode:
            if self.current_tok.matches(TT_KEYWORD, "suite"):
                suite_node = res.register(self._parse_suite_statement())
                if res.error:
                    return res
                return res.success(suite_node)

            if self.current_tok.matches(TT_KEYWORD, "test"):
                test_node = res.register(self._parse_test_case_statement())
                if res.error:
                    return res
                return res.success(test_node)

            if self.current_tok.matches(TT_KEYWORD, "async"):
                next_idx = self.tok_idx + 1
                if next_idx < len(self.tokens) and self.tokens[next_idx].matches(TT_KEYWORD, "test"):
                    async_tok = self.current_tok
                    res.register_advancement()
                    self.advance()
                    test_node = res.register(self._parse_test_case_statement(
                        is_async=True,
                        pos_start_override=async_tok.pos_start.copy(),
                    ))
                    if res.error:
                        return res
                    return res.success(test_node)

            if self.current_tok.matches(TT_KEYWORD, "skip"):
                skip_tok = self.current_tok
                res.register_advancement()
                self.advance()
                if not self.current_tok.matches(TT_KEYWORD, "test"):
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected 'test' after 'skip'",
                    ))
                test_node = res.register(self._parse_test_case_statement(
                    is_skipped=True,
                    pos_start_override=skip_tok.pos_start.copy(),
                ))
                if res.error:
                    return res
                return res.success(test_node)

            if self.current_tok.matches(TT_KEYWORD, "expect"):
                expect_node = res.register(self._parse_expect_statement())
                if res.error:
                    return res
                return res.success(expect_node)

            if self.suite_depth > 0 and self.current_tok.type == TT_KEYWORD and self.current_tok.value in self.HOOK_KEYWORDS:
                hook_node = res.register(self._parse_hook_statement())
                if res.error:
                    return res
                return res.success(hook_node)

        if self.current_tok.type == TT_AT:
            res.register_advancement()
            self.advance()

            if self.current_tok.matches(TT_KEYWORD, "import"):
                res.register_advancement()
                self.advance()

                if self.current_tok.type != TT_STRING:
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected module name (string)",
                    ))

                module_path_tok = self.current_tok
                res.register_advancement()
                self.advance()

                if not self.current_tok.matches(TT_KEYWORD, "as"):
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected 'as' after module name",
                    ))

                res.register_advancement()
                self.advance()

                if self.current_tok.type != TT_IDENTIFIER:
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected identifier for module alias",
                    ))

                alias_tok = self.current_tok
                res.register_advancement()
                self.advance()

                return res.success(ImportNode(module_path_tok, alias_tok, pos_start, self.current_tok.pos_start.copy()))

            if self.current_tok.matches(TT_IDENTIFIER, "off"):
                res.register_advancement()
                self.advance()
                feature_tok = self.current_tok
                if feature_tok.type not in (TT_IDENTIFIER, TT_KEYWORD) or feature_tok.value not in DISABLABLE_FEATURES:
                    return res.failure(InvalidSyntaxError(
                        feature_tok.pos_start, feature_tok.pos_end,
                        f"Expected an '@off' feature ({', '.join(sorted(DISABLABLE_FEATURES))})",
                    ))
                res.register_advancement()
                self.advance()
                if self.current_tok.type not in (TT_NEWLINE, TT_E0F):
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start, self.current_tok.pos_end,
                        "Unexpected tokens after '@off' directive",
                    ))
                return res.success(OffDirectiveNode(feature_tok.value, pos_start, feature_tok.pos_end))

            if self.current_tok.matches(TT_KEYWORD, "use"):
                res.register_advancement()
                self.advance()

                if self.current_tok.type not in (TT_IDENTIFIER, TT_KEYWORD):
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected directive name after '@use'",
                    ))

                directive_tok = self.current_tok
                res.register_advancement()
                self.advance()

                directive_name = str(directive_tok.value).lower()
                if directive_name not in VALID_DIRECTIVES:
                    return res.failure(InvalidSyntaxError(
                        directive_tok.pos_start, directive_tok.pos_end,
                        f"Unknown directive '@use {directive_name}'",
                    ))
                value = None
                has_as = False

                value_token_types = (TT_IDENTIFIER, TT_KEYWORD, TT_STRING, TT_INT, TT_FLOAT)

                if self.current_tok.matches(TT_KEYWORD, "as"):
                    has_as = True
                    res.register_advancement()
                    self.advance()
                    if self.current_tok.type not in value_token_types:
                        return res.failure(InvalidSyntaxError(
                            self.current_tok.pos_start,
                            self.current_tok.pos_end,
                            "Expected value after 'as' in '@use'",
                        ))
                    value = str(self.current_tok.value)
                    res.register_advancement()
                    self.advance()
                elif directive_name in {"config", "save"} and self.current_tok.type in value_token_types:
                    value = str(self.current_tok.value)
                    res.register_advancement()
                    self.advance()

                if self.current_tok.type not in (TT_NEWLINE, TT_E0F):
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Unexpected tokens after '@use' directive",
                    ))

                return res.success(UseDirectiveNode(directive_tok.value, pos_start, self.current_tok.pos_start.copy(), value=value, has_as=has_as))

            if self.current_tok.matches(TT_KEYWORD, "set"):
                res.register_advancement()
                self.advance()

                if self.current_tok.type not in (TT_IDENTIFIER, TT_KEYWORD):
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected name after '@set'",
                    ))

                lhs = self.current_tok.value
                res.register_advancement()
                self.advance()

                if self.current_tok.type == TT_DOT:
                    res.register_advancement()
                    self.advance()
                    if self.current_tok.type not in (TT_IDENTIFIER, TT_KEYWORD):
                        return res.failure(InvalidSyntaxError(
                            self.current_tok.pos_start,
                            self.current_tok.pos_end,
                            "Expected member name after '.'",
                        ))
                    lhs = lhs + "." + self.current_tok.value
                    res.register_advancement()
                    self.advance()

                if not self.current_tok.matches(TT_KEYWORD, "as"):
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected 'as' in '@set'",
                    ))
                res.register_advancement()
                self.advance()

                if self.current_tok.type not in (TT_IDENTIFIER, TT_KEYWORD, TT_STRING, TT_INT, TT_FLOAT):
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected value or name after 'as' in '@set'",
                    ))

                rhs = str(self.current_tok.value)
                res.register_advancement()
                self.advance()

                return res.success(SetDirectiveNode(lhs, rhs, pos_start, self.current_tok.pos_start.copy()))

            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected 'import', 'use', 'off' or 'set' after '@'",
            ))

        if self.current_tok.matches(TT_KEYWORD, "return"):
            res.register_advancement()
            self.advance()

            checkpoint = len(self.layout or ())
            expr = res.try_register(self.expr())
            if not expr:
                self._restore_layout(checkpoint)
                self.reverse(res.to_reverse_count)
            return res.success(ReturnNode(expr, pos_start, self.current_tok.pos_start.copy()))

        if self.current_tok.matches(TT_KEYWORD, "throw"):
            res.register_advancement()
            self.advance()

            message_node = res.register(self.expr())
            if res.error:
                return res

            return res.success(ThrowNode(message_node, pos_start, message_node.pos_end))

        if self.current_tok.matches(TT_KEYWORD, "type"):
            res.register_advancement()
            self.advance()

            if self.current_tok.type != TT_IDENTIFIER:
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start,
                    self.current_tok.pos_end,
                    "Expected type name after 'type'",
                ))

            name_tok = self.current_tok
            res.register_advancement()
            self.advance()

            type_params = []
            if self.current_tok.type == TT_LT:
                self._mark_layout("generic")
                res.register_advancement()
                self.advance()

                if self.current_tok.type != TT_IDENTIFIER:
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected type parameter name after '<'",
                    ))

                type_params.append(self.current_tok.value)
                res.register_advancement()
                self.advance()

                while self.current_tok.type == TT_COMMA:
                    res.register_advancement()
                    self.advance()

                    if self.current_tok.type != TT_IDENTIFIER:
                        return res.failure(InvalidSyntaxError(
                            self.current_tok.pos_start,
                            self.current_tok.pos_end,
                            "Expected type parameter name after ','",
                        ))

                    type_params.append(self.current_tok.value)
                    res.register_advancement()
                    self.advance()

                if self.current_tok.type != TT_GT:
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected '>' to close type parameters",
                    ))
                self._mark_layout("generic")
                res.register_advancement()
                self.advance()

            if self.current_tok.type != TT_EQ:
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start,
                    self.current_tok.pos_end,
                    "Expected '=' after type name",
                ))
            res.register_advancement()
            self.advance()

            if self.current_tok.type == TT_LBRACE:
                dict_ann = res.register(self._parse_dict_type_def())
                if res.error:
                    return res
                dict_ann.type_params = type_params
                return res.success(TypeAliasNode(name_tok, dict_ann, pos_start, self.current_tok.pos_start.copy()))

            type_ann = res.register(self.parse_type_annotation())
            if res.error:
                return res
            type_ann.type_params = type_params
            return res.success(TypeAliasNode(name_tok, type_ann, pos_start, type_ann.pos_end))

        if self.current_tok.matches(TT_KEYWORD, "enum"):
            enum_node = res.register(self.enum_def())
            if res.error:
                return res
            return res.success(enum_node)

        if self.current_tok.matches(TT_KEYWORD, "trait"):
            trait_node = res.register(self.trait_def())
            if res.error:
                return res
            return res.success(trait_node)

        if self.current_tok.matches(TT_KEYWORD, "try"):
            try_node = res.register(self.try_expr())
            if res.error:
                return res
            return res.success(try_node)

        if self.current_tok.matches(TT_KEYWORD, "match"):
            match_node = res.register(self.match_expr())
            if res.error:
                return res
            return res.success(match_node)

        if self.current_tok.matches(TT_KEYWORD, "defer"):
            res.register_advancement()
            self.advance()

            deferred_expr = res.register(self.expr())
            if res.error:
                return res

            return res.success(DeferNode(
                deferred_expr,
                pos_start,
                deferred_expr.pos_end,
            ))

        if self.current_tok.matches(TT_KEYWORD, "continue"):
            res.register_advancement()
            self.advance()
            return res.success(ContinueNode(pos_start, self.current_tok.pos_start.copy()))

        if self.current_tok.matches(TT_KEYWORD, "break"):
            res.register_advancement()
            self.advance()
            return res.success(BreakNode(pos_start, self.current_tok.pos_start.copy()))

        expr = res.register(self.expr())
        if res.error:
            return res

        return res.success(expr)

    def _parse_var_declaration(self):
        res = ParseResult()
        declaration_tok = self.current_tok
        is_const = declaration_tok.value == "const"
        res.register_advancement()
        self.advance()

        if self.current_tok.type != TT_IDENTIFIER:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start, self.current_tok.pos_end,
                f"Expected variable name after '{declaration_tok.value}'",
            ))

        var_name = self.current_tok
        res.register_advancement()
        self.advance()

        annotation = None
        if self.current_tok.type == TT_COLON:
            res.register_advancement()
            self.advance()
            annotation = res.register(self.parse_type_annotation())
            if res.error:
                return res
            annotation = self._try_parse_size_constraint(annotation, res)
            if res.error:
                return res

        value = None
        if self.current_tok.type == TT_EQ:
            res.register_advancement()
            self.advance()
            value = res.register(self.expr())
            if res.error:
                return res
        elif is_const or annotation is None:
            message = (
                "Constants must be initialized. Expected '=' after constant name"
                if is_const else "Expected '=' after variable name or a type annotation"
            )
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start, self.current_tok.pos_end, message,
            ))

        return res.success(VarAssignNode(
            var_name, value, annotation, is_const=is_const, declaration_tok=declaration_tok,
        ))

    def expr(self):
        res = ParseResult()

        if self.current_tok.type == TT_KEYWORD and self.current_tok.value in ("var", "const"):
            return self._parse_var_declaration()

        if self.current_tok.type == TT_IDENTIFIER:
            next_idx = self.tok_idx + 1
            if next_idx < len(self.tokens) and self.tokens[next_idx].type in (TT_EQ, *COMPOUND_ASSIGN_OPS):
                var_name = self.current_tok
                res.register_advancement()
                self.advance()
                assign_tok = self.current_tok
                res.register_advancement()
                self.advance()
                expr = res.register(self.expr())
                if res.error:
                    return res
                if assign_tok.type in COMPOUND_ASSIGN_OPS:
                    op_tok = Token(
                        COMPOUND_ASSIGN_OPS[assign_tok.type],
                        pos_start=assign_tok.pos_start,
                        pos_end=assign_tok.pos_end,
                    )
                    expr = BinOpNode(VarAccessNode(var_name), op_tok, expr)
                return res.success(VarAssignNode(var_name, expr, None, is_reassign=True))

        node = res.register(self.bin_op(self.comp_expr, LOGICAL_BIN_OPS))

        if res.error:
            return res

        if self.current_tok.type == TT_EQ or self.current_tok.type in COMPOUND_ASSIGN_OPS:
            if not isinstance(node, DictSubscriptNode):
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start,
                    self.current_tok.pos_end,
                    f"Expected assignable target before {self.describe_token(self.current_tok)}",
                ))
            assign_tok = self.current_tok
            res.register_advancement()
            self.advance()
            value = res.register(self.expr())
            if res.error:
                return res
            if assign_tok.type in COMPOUND_ASSIGN_OPS:
                op_tok = Token(
                    COMPOUND_ASSIGN_OPS[assign_tok.type],
                    pos_start=assign_tok.pos_start,
                    pos_end=assign_tok.pos_end,
                )
                value = BinOpNode(node, op_tok, value)
            return res.success(SubscriptAssignNode(node, value, node.pos_start, value.pos_end))

        if self.current_tok.type == TT_NULLCOAL:
            res.register_advancement()
            self.advance()
            right = res.register(self.bin_op(self.comp_expr, LOGICAL_BIN_OPS))
            if res.error:
                return res
            return res.success(NullCoalNode(node, right))

        if self.current_tok.type == TT_TILDE:
            true_node = node
            res.register_advancement()
            self.advance()

            cond_node = res.register(self.bin_op(self.comp_expr, LOGICAL_BIN_OPS))
            if res.error:
                return res

            if self.current_tok.type != TT_TILDE:
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start,
                    self.current_tok.pos_end,
                    "Expected '~' (ternary false branch)",
                ))
            res.register_advancement()
            self.advance()

            false_node = res.register(self.bin_op(self.comp_expr, LOGICAL_BIN_OPS))
            if res.error:
                return res

            return res.success(TernaryOpNode(true_node, cond_node, false_node))

        return res.success(node)

    def _parse_parameters(self, is_trait=False):
        res = ParseResult()
        if self.current_tok.type != TT_LPAREN:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start, self.current_tok.pos_end, "Expected '('",
            ))
        self._mark_layout("attached")
        res.register_advancement()
        self.advance()
        self._skip_line_breaks(res)

        names = []
        annotations = []
        defaults = []
        if self.current_tok.type != TT_RPAREN:
            while True:
                token = self.current_tok
                if token.type != TT_IDENTIFIER:
                    return res.failure(InvalidSyntaxError(
                        token.pos_start, token.pos_end, "Expected parameter name",
                    ))
                names.append(token)
                res.register_advancement()
                self.advance()

                annotation = None
                if self.current_tok.type == TT_COLON:
                    res.register_advancement()
                    self.advance()
                    self._skip_line_breaks(res)
                    annotation = res.register(self.parse_type_annotation())
                    if res.error:
                        return res
                elif is_trait:
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start, self.current_tok.pos_end,
                        "Expected ':' before trait parameter type",
                    ))
                annotations.append(annotation)
                self._skip_line_breaks(res)

                default = None
                if not is_trait and self.current_tok.type == TT_EQ:
                    res.register_advancement()
                    self.advance()
                    default = res.register(self._parse_continued_expr())
                    if res.error:
                        return res
                defaults.append(default)

                if self.current_tok.type != TT_COMMA:
                    break
                res.register_advancement()
                self.advance()
                self._skip_line_breaks(res)

        if self.current_tok.type != TT_RPAREN:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start, self.current_tok.pos_end, "Expected ',' or ')'",
            ))
        res.register_advancement()
        self.advance()
        return res.success((names, annotations, defaults))

    def _parse_function_block(self, is_async):
        res = ParseResult()
        body = res.register(self._parse_with_async_scope(self._block_statements, is_async))
        if res.error:
            return res
        if not self.current_tok.matches(TT_KEYWORD, "end"):
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start, self.current_tok.pos_end, "Expected 'end'",
            ))
        res.register_advancement()
        self.advance()
        return res.success(body)

    def _try_parse_function_result(self, is_async):
        res = ParseResult()
        if self.current_tok.type != TT_COLON:
            return res.success(None)

        start_index = self.tok_idx
        checkpoint = len(self.layout or ())
        res.register_advancement()
        self.advance()
        annotation = res.register(self.parse_type_annotation())
        if not res.error:
            if self.current_tok.type == TT_ARROW:
                return res.success((annotation, None))
            if self.current_tok.type == TT_COLON:
                res.register_advancement()
                self.advance()
            if self._is_line_break(self.current_tok):
                body = res.register(self._parse_function_block(is_async))
                if not res.error:
                    return res.success((annotation, body))

        self._restore_layout(checkpoint)
        self.tok_idx = start_index
        self.update_current_tok()
        return ParseResult().success(None)

    def func_def(self, is_async=False, pos_start_override=None):
        res = ParseResult()
        func_pos_start = pos_start_override or self.current_tok.pos_start.copy()

        if not self.current_tok.matches(TT_KEYWORD, "func"):
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start, self.current_tok.pos_end, "Expected 'func'",
            ))
        res.register_advancement()
        self.advance()

        type_params = res.register(self._parse_explicit_type_params())
        if res.error:
            return res

        var_name_tok = None
        if self.current_tok.type == TT_IDENTIFIER:
            var_name_tok = self.current_tok
            res.register_advancement()
            self.advance()

        parameters = res.register(self._parse_parameters())
        if res.error:
            return res
        arg_name_toks, arg_types, arg_defaults = parameters

        result = res.register(self._try_parse_function_result(is_async))
        return_type, body = result if result is not None else (None, None)
        auto_return = False
        if body is None:
            arrow_body = self.current_tok.type == TT_ARROW
            if arrow_body:
                res.register_advancement()
                self.advance()
            else:
                res.register(self._parse_block_separator())
                if res.error:
                    return res
            if self.current_tok.type == TT_NEWLINE and not arrow_body:
                body = res.register(self._parse_function_block(is_async))
            else:
                auto_return = True
                body = res.register(self._parse_with_async_scope(self.expr, is_async))
            if res.error:
                return res

        for annotation in (*arg_types, return_type):
            for parameter in self._extract_type_params_from_annotation(annotation):
                if parameter not in type_params:
                    type_params.append(parameter)

        node = FuncDefNode(
            var_name_tok, arg_name_toks, body, auto_return,
            return_type, arg_types, arg_defaults, type_params, is_async=is_async,
        )
        node.pos_start = func_pos_start
        return res.success(node)

    def bin_op(self, func_a, ops, func_b=None):
        if func_b is None:
            func_b = func_a

        res = ParseResult()
        left = res.register(func_a())
        if res.error:
            return res

        while True:
            op_index = self.tok_idx
            if self.continued_expression_depth:
                while self._is_line_break(self.tokens[op_index]):
                    op_index += 1
            op_tok = self.tokens[op_index]
            if op_tok.type not in ops and (op_tok.type, op_tok.value) not in ops:
                break
            self._skip_line_breaks(res)
            res.register_advancement()
            self.advance()
            if self.continued_expression_depth:
                self._skip_line_breaks(res)
            right = res.register(func_b())
            if res.error:
                return res
            left = BinOpNode(left, op_tok, right)

        return res.success(left)
