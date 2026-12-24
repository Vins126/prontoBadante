# 0010. Files of the qualifications: encrypted in PostgreSQL, scanned by our ClamAV

Date: 2026-12-23 · Status: accepted

## Context
Operators check the original of a qualification in person. Seeing it before saves a wasted meeting, but
a certificate carries personal data, and a file from outside can carry a virus.

## Decision
- One PDF, JPEG or PNG of at most 10 MB for each qualification, recognised from its bytes.
- ClamAV (GPL-2.0) runs as a separate service on our server. The API sends it the file over the private
  network. No scan, no file: an unreachable scanner refuses the upload.
- The bytes are kept in `qualification_documents`, encrypted with AES-256-GCM. The key derives from
  `SECRET_KEY`, the row id is authenticated with them.
- PostgreSQL, not a folder: one backup, one restore, and the erasure of a caregiver deletes the files by
  cascade. With a few hundred caregivers this is a few GB at most.
- After the verification the file is frozen: a new one needs a new qualification.
- The verification in person stays. A file never verifies a qualification by itself.

## Consequences
- Changing `SECRET_KEY` makes the files unreadable, as it already does with the 2FA: they are sent again.
- Whoever has both the database and `.env` reads the files. The encryption protects a stolen copy of the
  database alone.
- Certificates can state nationality, which this system must not use. The page tells the caregiver that
  she can cover it, and no matching code or prompt can read the files (test).
- Photos keep what the phone wrote in them, such as the place. Only operators and the caregiver open them.
- The backups grow with the files: 14 daily copies of each.
- ClamAV needs about 1.5 GB of memory and internet access to update its signatures.
