TT_INT = "INT"
TT_FLOAT = "FLOAT"
TT_STRING = "STRING"
TT_FSTRING = "FSTRING"

TT_PLUS = "PLUS"
TT_MINUS = "MINUS"
TT_PLUSPLUS = "PLUSPLUS"
TT_MINUSMINUS = "MINUSMINUS"
TT_MUL = "MUL"
TT_DIV = "DIV"
TT_MOD = "MOD"
TT_PLUS_EQ = "PLUS_EQ"
TT_MINUS_EQ = "MINUS_EQ"
TT_MUL_EQ = "MUL_EQ"
TT_DIV_EQ = "DIV_EQ"
TT_MOD_EQ = "MOD_EQ"
TT_POW = "POW"
TT_TILDE = "TILDE"

TT_LPAREN = "LPAREN"
TT_RPAREN = "RPAREN"
TT_LSQUARE = "LSQUARE"
TT_RSQUARE = "RSQUARE"
TT_LBRACE = "LBRACE"
TT_RBRACE = "RBRACE"

TT_E0F = "E0F"

TT_IDENTIFIER = "IDENTIFIER"
TT_KEYWORD = "KEYWORD"
TT_EQ = "EQ"

TT_EE = "EE"
TT_NE = "NE"
TT_LT = "LT"
TT_GT = "GT"
TT_LTE = "LTE"
TT_GTE = "GTE"

TT_COMMA = "COMMA"
TT_ARROW = "ARROW"
TT_PIPE = "PIPE"

TT_NEWLINE = "NEWLINE"
TT_COMMENT = "COMMENT"

TT_COLON = "COLON"
TT_DOT = "DOT"
TT_AT = "AT"
TT_QUESTION = "QUESTION"
TT_NULLCOAL = "NULLCOAL"

TOKEN_DISPLAY_NAMES = {
    TT_E0F: "end of file",
    TT_NEWLINE: "newline",
    TT_PLUS: "'+'",
    TT_MINUS: "'-'",
    TT_PLUSPLUS: "'++'",
    TT_MINUSMINUS: "'--'",
    TT_MUL: "'*'",
    TT_DIV: "'/'",
    TT_MOD: "'%'",
    TT_PLUS_EQ: "'+='",
    TT_MINUS_EQ: "'-='",
    TT_MUL_EQ: "'*='",
    TT_DIV_EQ: "'/='",
    TT_MOD_EQ: "'%='",
    TT_POW: "'^'",
    TT_EQ: "'='",
    TT_EE: "'=='",
    TT_NE: "'!='",
    TT_LT: "'<'",
    TT_GT: "'>'",
    TT_LTE: "'<='",
    TT_GTE: "'>='",
    TT_LPAREN: "'('",
    TT_RPAREN: "')'",
    TT_LSQUARE: "'['",
    TT_RSQUARE: "']'",
    TT_LBRACE: "'{'",
    TT_RBRACE: "'}'",
    TT_COMMA: "','",
    TT_PIPE: "'|'",
    TT_COLON: "':'",
    TT_DOT: "'.'",
    TT_AT: "'@'",
    TT_TILDE: "'~'",
    TT_QUESTION: "'?'",
    TT_NULLCOAL: "'??'",
}
