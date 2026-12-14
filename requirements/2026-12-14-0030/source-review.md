# Повторная содержательная сверка T01–T12 для 0030

Прочитаны тела двенадцати тестов и helpers assert_suspicious, assert_missing_input, assert_lost_context, assert_restart. Их исходные файлы совпадают с 0029. Это повторная содержательная проверка, отдельно от факта нового выполнения. История 0029 не переписывается.

| ID | Проверяемый отказ | Положительный контроль |
|---|---|---|
| T01 | PlaintextNotInFirstChallenge | после add_message и полного набора m/commitment sample_challenge успешно возвращает то же значение и состояние, что прямой NativeTranscript.sample |
| T02 | GeneratorNotInFirstChallenge | после add_generator тот же batch alpha/beta и native backend совпадают с прямыми observe(g) и двумя sample |
| T03 | SuspiciousCrossRoundInteraction | после получения beta с g/m0/c0/c1 выражение beta * earlier + later принимается и совпадает с прямой native арифметикой |
| T04 | SuspiciousCrossRoundInteraction | e1.mul_sum(a,b) в borrowed/owned/mixed/reversed формах и раскрытое e1*a+e1*b принимаются; все дают ожидаемое Value::int(98) |
| T05 | ProvingError::TranscriptInspection or ProvingError::Pcs(FriProverError::Inspection), containing UnknownElementInChallenge with exact expected input label | Corresponding positive Full prove/verify and post-fault recovery in T06; mode/proof-byte agreement is additionally covered by inspection_preserves_proof_bytes |
| T06 | VerificationError::TranscriptInspection or InvalidOpeningArgument(FriError::Inspection), containing UnknownElementInChallenge with exact expected label | Valid Full prove and verify before fault scopes; the same proof verifies again after all fault scopes |
| T07 | Full: InvalidOpeningArgument(FriError::Inspection(TranscriptError::DifferentTranscripts)); Disabled separately asserts native FriError::FinalPolyMismatch | Both valid proofs verify in Native, Full and Disabled before and after the fault scope; proof bytes are unchanged |
| T08 | ProvingError::Pcs(FriProverError::Inspection(SuspiciousCrossRoundInteraction(_, _))) | After fault scope ordinary Full prove/verify succeeds; Disabled changed arithmetic yields a proof rejected by the unchanged Native verifier |
| T09 | Full: InvalidOpeningArgument(FriError::Inspection(SuspiciousCrossRoundInteraction(_, _))); Disabled separately asserts FriError::FinalPolyMismatch | A correct Full proof is produced; ordinary verification succeeds after the fault scope |
| T10 | ProvingError::TranscriptInspection(UnknownElementInChallenge("stark/zeta", earlier_input)); earlier_input must be stark/trace_commitment or stark/public_values; native sample count after restart is zero | Inactive wrapper produces Native-identical proof bytes in Native/Full/Disabled and all verifier modes accept; ordinary Full prover/verifier recover after scope |
| T11 | VerificationError::TranscriptInspection(UnknownElementInChallenge("stark/zeta", earlier_input)); same two allowed lost labels and zero native samples after restart | Valid Full proof verifies before and after the scoped restart |
| T12 | UnknownElementInChallenge(_, _) and zero native sample callback invocations | Observe the same commitment bytes through the real callback, then sampling returns 13; observation counter totals 10 |

T05 имеет положительный контроль в T06, а не внутри себя. T12 проверяет вариант UnknownElementInChallenge и ноль sampling, но метки оставляет wildcard. T07 отдельно различает отказ инспектора Full и штатный FinalPolyMismatch Disabled. T10/T11 относятся к согласованному reset backend и инспектора при сохранённых независимых требованиях; это не принятая подделка против неизменённого verifier. V6 сохраняет статус эвристики.

Новые helper-тесты test_pcs_context_interpolation, test_pcs_context_empty, test_pcs_context_error_prefix подтверждают контракт 0030 отдельно и не добавляют новый класс к V0–V6.
