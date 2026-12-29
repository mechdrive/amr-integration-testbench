(* IEC 61131-3 example. Map R[0..13] to a dedicated synthetic holding register bank. *)
PROGRAM Pickup
VAR
    R : ARRAY[0..13] OF UINT;
    phase : UINT := 0;
    cmd : UINT;
END_VAR
IF R[11] = 0 THEN
    phase := 0;
    R[12] := 0;
    R[13] := 0;
ELSIF R[11] <> R[13] THEN
    cmd := 0;
    IF phase < 3 THEN
        IF R[0] >= 8 THEN cmd := 4;
        ELSIF R[7] = 1 THEN
            IF R[9] = 1 THEN cmd := 5;
            ELSIF (R[8] = 1) OR ((phase <> 0) AND (R[2] = 0)) THEN cmd := 4;
            ELSIF (phase = 0) AND (R[2] = 1) AND (R[3] = 1) THEN
                IF R[5] = 1 THEN cmd := 4; ELSE cmd := 1; END_IF;
            ELSIF (phase = 1) AND (R[4] = R[1]) THEN cmd := 2;
            ELSIF (phase = 2) AND (R[5] = 1) AND (R[6] = R[1]) THEN cmd := 3;
            END_IF;
        END_IF;
    END_IF;
    IF cmd <> 0 THEN phase := cmd; END_IF;
    R[12] := cmd;
    R[13] := R[11];
END_IF;
END_PROGRAM
