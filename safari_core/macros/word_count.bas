10 REM Count the words in the document
20 W = 0
30 FOR EACH L$ IN DOC
40 FOR EACH WORD$ IN SPLIT(L$, " ")
50 IF WORD$ <> "" THEN W = W + 1
60 NEXT
70 NEXT
80 PRINT "Words: "; W; "    Lines: "; DOCLINES
