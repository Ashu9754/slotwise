---
paths:
  - "app/services/**/*.py"
---
- The first line of every public service function is `actor.require(...)`.
- Services call `session.flush()`, never `session.commit()`. The request owns
  the transaction.
