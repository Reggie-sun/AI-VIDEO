# Gemini Media Operator Permissions

| Operation | Allowed | Owner / condition |
| --- | --- | --- |
| Read exact MP4 | yes | source SHA must match before and after read |
| Gemini audio-understand | yes | existing one-use operator permit |
| Gemini video/GMI analysis | yes | exact artifact SHA and isolated review copy |
| Write evidence receipt | yes | selected run `evidence/` only |
| Write repair proposal | yes | `evidence/gemini-repair-proposal/` only |
| Mutate Shot/Registry/Manifest | no | ProductionStateCommitter remains sole owner |
| Call Jimeng CLI | no | JimengCliTransport remains sole transport |
| Declare PASS | no | QA owner, GMI and HUMAN gates remain separate |
| Declare HUMAN acceptance | no | user must complete full 1.0x watch |

The operator is execution-capable for Gemini analysis. Its write authority is
limited to evidence and proposal artifacts so it cannot form a second control
plane.
