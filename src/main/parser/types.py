import re

from src.error.message.invalidsyntax import InvalidSyntaxError
from src.main.parser.result import ParseResult
from src.nodes.types.enumdef import EnumDefNode, EnumVariantSignature
from src.nodes.types.traitdef import TraitDefNode, TraitMethodSignature
from src.nodes.types.typeannotation import TypeAnnotationNode, DictTypeAnnotation
from src.var.token import (
    TT_IDENTIFIER,
    TT_KEYWORD,
    TT_STRING,
    TT_INT,
    TT_LPAREN,
    TT_RPAREN,
    TT_LSQUARE,
    TT_RSQUARE,
    TT_LBRACE,
    TT_RBRACE,
    TT_LT,
    TT_GT,
    TT_EQ,
    TT_COMMA,
    TT_PIPE,
    TT_COLON,
    TT_DOT,
    TT_QUESTION,
    TT_NEWLINE,
    TT_E0F,
)
from src.var.type_system import CONCRETE_TYPE_NAMES


class ParserTypesMixin:
    def parse_type_annotation(self):
        res = ParseResult()
        pos_start = self.current_tok.pos_start.copy()
        is_array = self.current_tok.type == TT_LSQUARE
        if is_array:
            res.register_advancement()
            self.advance()

        type_parts = []
        while True:
            part = res.register(self._parse_single_type())
            if res.error:
                return res
            type_parts.append(part)

            if self.current_tok.type == TT_QUESTION:
                res.register_advancement()
                self.advance()
                if "null" not in type_parts:
                    type_parts.append("null")

            if self.current_tok.type != TT_PIPE:
                break
            res.register_advancement()
            self.advance()

        if is_array:
            if self.current_tok.type != TT_RSQUARE:
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start, self.current_tok.pos_end,
                    "Expected ']' to close array type annotation",
                ))
            res.register_advancement()
            self.advance()

        pos_end = self.tokens[self.tok_idx - 1].pos_end.copy()
        if is_array:
            return res.success(TypeAnnotationNode(["array"], pos_start, pos_end, array_elem_types=type_parts))
        return res.success(TypeAnnotationNode(type_parts, pos_start, pos_end))

    def _try_parse_size_constraint(self, type_ann, res):
        if self.current_tok.type != TT_LPAREN:
            return type_ann

        is_array_ann = (
            (type_ann.array_elem_types is not None)
            or ("array" in type_ann.type_parts)
        )
        if not is_array_ann:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Size constraint (...) is only allowed for array type annotations",
            ))

        self._mark_layout("attached")
        res.register_advancement()
        self.advance()

        if self.current_tok.type != TT_INT:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected a positive integer for array size constraint",
            ))

        size_val = self.current_tok.value
        if not isinstance(size_val, int) or size_val <= 0:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Array size must be a positive integer",
            ))

        res.register_advancement()
        self.advance()

        if self.current_tok.type != TT_RPAREN:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected ')' after array size",
            ))

        res.register_advancement()
        self.advance()

        type_ann.pos_end = self.tokens[self.tok_idx - 1].pos_end.copy()
        type_ann.max_size = size_val
        return type_ann

    def _parse_single_type(self):
        res = ParseResult()
        token = self.current_tok
        if token.type == TT_STRING:
            res.register_advancement()
            self.advance()
            return res.success(f'"{token.value}"')

        if token.type not in (TT_IDENTIFIER, TT_KEYWORD):
            return res.failure(InvalidSyntaxError(
                token.pos_start, token.pos_end, "Expected type name or string literal",
            ))

        name = token.value
        res.register_advancement()
        self.advance()
        while self.current_tok.type == TT_DOT:
            res.register_advancement()
            self.advance()
            if self.current_tok.type not in (TT_IDENTIFIER, TT_KEYWORD):
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start, self.current_tok.pos_end, "Expected qualified type name",
                ))
            name += "." + self.current_tok.value
            res.register_advancement()
            self.advance()

        if self.current_tok.type == TT_LT:
            self._mark_layout("generic")
            res.register_advancement()
            self.advance()
            type_args = []
            while True:
                type_args.append(res.register(self._parse_single_type()))
                if res.error:
                    return res
                if self.current_tok.type not in (TT_COMMA, TT_PIPE):
                    break
                res.register_advancement()
                self.advance()

            if self.current_tok.type != TT_GT:
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start, self.current_tok.pos_end, "Expected '>' after type arguments",
                ))
            self._mark_layout("generic")
            res.register_advancement()
            self.advance()
            name = f"{name}<{', '.join(type_args)}>"

        return res.success(name)

    def _is_type_parameter_string(self, s):
        if not s:
            return False
        if "<" in s or "|" in s or s.startswith('"'):
            return False
        if s.lower() in CONCRETE_TYPE_NAMES:
            return False
        return s and (s[0].isupper() or (len(s) <= 3 and s.isalpha()))

    def _extract_type_params_from_annotation(self, ann):
        if ann is None or not ann.type_parts:
            return []

        type_str = ann.type_parts[0]

        if "<" in type_str and ">" in type_str:
            start = type_str.index("<") + 1
            end = type_str.index(">")
            params_str = type_str[start:end]
            params = [p.strip() for p in params_str.split(",")]
            params = [p for p in params if p]
            return params

        return []

    def _parse_explicit_type_params(self):
        res = ParseResult()
        if self.current_tok.type != TT_LT:
            return res.success([])

        self._mark_layout("generic")
        res.register_advancement()
        self.advance()
        type_params = []

        while True:
            token = self.current_tok
            if token.type != TT_IDENTIFIER or not self._is_type_parameter_string(token.value):
                return res.failure(InvalidSyntaxError(
                    token.pos_start, token.pos_end, "Expected generic type parameter",
                ))
            type_params.append(token.value)
            res.register_advancement()
            self.advance()
            if self.current_tok.type != TT_COMMA:
                break
            res.register_advancement()
            self.advance()

        if self.current_tok.type != TT_GT:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start, self.current_tok.pos_end, "Expected '>' after type parameters",
            ))
        self._mark_layout("generic")
        res.register_advancement()
        self.advance()
        return res.success(type_params)

    def _parse_dict_type_def(self):
        res = ParseResult()
        pos_start = self.current_tok.pos_start.copy()
        fields = {}

        res.register_advancement()
        self.advance()

        while self.current_tok.type == TT_NEWLINE:
            res.register_advancement()
            self.advance()

        while self.current_tok.type != TT_RBRACE and self.current_tok.type != TT_E0F:
            if self.current_tok.type not in (TT_IDENTIFIER, TT_KEYWORD):
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start,
                    self.current_tok.pos_end,
                    "Expected field name in dict type definition",
                ))

            field_name = self.current_tok.value
            res.register_advancement()
            self.advance()

            if self.current_tok.type != TT_COLON:
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start, self.current_tok.pos_end,
                    f"Expected ':' after field name '{field_name}'",
                ))
            res.register_advancement()
            self.advance()
            self._skip_line_breaks(res)

            if self.current_tok.type == TT_LBRACE:
                annotation = res.register(self._parse_dict_type_def())
            else:
                annotation = res.register(self.parse_type_annotation())
            if res.error:
                return res
            fields[field_name] = annotation

            if self.current_tok.type == TT_COMMA:
                res.register_advancement()
                self.advance()

            while self.current_tok.type == TT_NEWLINE:
                res.register_advancement()
                self.advance()

        if self.current_tok.type != TT_RBRACE:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected '}' to close dict type definition",
            ))

        pos_end = self.current_tok.pos_end.copy()
        res.register_advancement()
        self.advance()

        return res.success(DictTypeAnnotation(fields, pos_start, pos_end))

    def enum_def(self):
        res = ParseResult()
        pos_start = self.current_tok.pos_start.copy()

        if not self.current_tok.matches(TT_KEYWORD, "enum"):
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected 'enum'",
            ))

        res.register_advancement()
        self.advance()

        if self.current_tok.type != TT_IDENTIFIER:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected enum name after 'enum'",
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
                "Expected '=' after enum name",
            ))

        res.register_advancement()
        self.advance()

        if self.current_tok.type != TT_LBRACE:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected '{' after '=' in enum definition",
            ))

        res.register_advancement()
        self.advance()

        variants = []

        while self.current_tok.type == TT_NEWLINE:
            res.register_advancement()
            self.advance()

        while self.current_tok.type != TT_RBRACE and self.current_tok.type != TT_E0F:
            if self.current_tok.type not in (TT_IDENTIFIER, TT_KEYWORD):
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start,
                    self.current_tok.pos_end,
                    "Expected variant name in enum definition",
                ))

            variant_name_tok = self.current_tok
            variant_name = variant_name_tok.value
            if not re.match(r"^[A-Z][a-zA-Z0-9_]*$", variant_name):
                return res.failure(InvalidSyntaxError(
                    variant_name_tok.pos_start,
                    variant_name_tok.pos_end,
                    "Enum variant names must start with an uppercase letter and use only letters, numbers, and underscores",
                ))

            res.register_advancement()
            self.advance()

            payload_type = None
            if self.current_tok.type == TT_LPAREN:
                self._mark_layout("attached")
                res.register_advancement()
                self.advance()

                payload_part = res.register(self._parse_single_type())
                if res.error:
                    return res

                payload_type = TypeAnnotationNode([payload_part], variant_name_tok.pos_start, self.current_tok.pos_start.copy())

                if self.current_tok.type != TT_RPAREN:
                    return res.failure(InvalidSyntaxError(
                        self.current_tok.pos_start,
                        self.current_tok.pos_end,
                        "Expected ')' after enum variant payload type",
                    ))
                res.register_advancement()
                self.advance()

            variants.append(EnumVariantSignature(variant_name, payload_type, variant_name_tok.pos_start, variant_name_tok.pos_end))

            if self.current_tok.type == TT_COMMA:
                res.register_advancement()
                self.advance()

            while self.current_tok.type == TT_NEWLINE:
                res.register_advancement()
                self.advance()

        if self.current_tok.type != TT_RBRACE:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected '}' to close enum definition",
            ))

        pos_end = self.current_tok.pos_end.copy()
        res.register_advancement()
        self.advance()

        return res.success(EnumDefNode(name_tok, variants, pos_start, pos_end, type_params))

    def trait_def(self):
        res = ParseResult()

        if not self.current_tok.matches(TT_KEYWORD, "trait"):
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected 'trait'",
            ))

        res.register_advancement()
        self.advance()

        if self.current_tok.type != TT_IDENTIFIER:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected trait name after 'trait'",
            ))

        name_tok = self.current_tok
        pos_start = name_tok.pos_start.copy()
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
                "Expected '=' after trait name",
            ))
        res.register_advancement()
        self.advance()

        if self.current_tok.type != TT_LBRACE:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected '{' after '=' in trait definition",
            ))
        res.register_advancement()
        self.advance()

        while self.current_tok.type == TT_NEWLINE:
            res.register_advancement()
            self.advance()

        methods = []
        while self.current_tok.type != TT_RBRACE and self.current_tok.type != TT_E0F:
            if not self.current_tok.matches(TT_KEYWORD, "func"):
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start,
                    self.current_tok.pos_end,
                    "Expected 'func' in trait definition",
                ))

            res.register_advancement()
            self.advance()

            if self.current_tok.type != TT_IDENTIFIER:
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start,
                    self.current_tok.pos_end,
                    "Expected method name",
                ))

            method_name = self.current_tok.value
            res.register_advancement()
            self.advance()

            parameters = res.register(self._parse_parameters(is_trait=True))
            if res.error:
                return res
            arg_name_toks, arg_types, _ = parameters
            arg_names = [token.value for token in arg_name_toks]

            if self.current_tok.type != TT_COLON:
                return res.failure(InvalidSyntaxError(
                    self.current_tok.pos_start, self.current_tok.pos_end,
                    "Expected ':' before trait method return type",
                ))
            res.register_advancement()
            self.advance()
            return_type = res.register(self.parse_type_annotation())
            if res.error:
                return res

            method_sig = TraitMethodSignature(
                method_name,
                return_type,
                arg_types,
                arg_names,
            )
            methods.append(method_sig)

            if self.current_tok.type == TT_COMMA:
                res.register_advancement()
                self.advance()

            while self.current_tok.type == TT_NEWLINE:
                res.register_advancement()
                self.advance()

        if self.current_tok.type != TT_RBRACE:
            return res.failure(InvalidSyntaxError(
                self.current_tok.pos_start,
                self.current_tok.pos_end,
                "Expected '}' to close trait definition",
            ))

        pos_end = self.current_tok.pos_end.copy()
        res.register_advancement()
        self.advance()

        trait_node = TraitDefNode(name_tok, methods, pos_start, pos_end, type_params)
        return res.success(trait_node)
