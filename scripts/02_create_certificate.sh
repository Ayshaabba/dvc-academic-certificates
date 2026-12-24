#!/usr/bin/env bash
# Usage: 02_create_certificate.sh <issuer> <name> <student-id> <degree> <gpa> <out>
source "$(dirname "$0")/common.sh"
ISSUER="${1:?issuer}"; STU="${2:?name}"; SID="${3:?id}"
DEG="${4:?degree}"; GPA="${5:?gpa}"; OUT="${6:?out}"
DID=$(cat "$KEYS/$ISSUER.did")
# The student number is never stored in clear: only a truncated hash of it
SUBJ=$(printf '%s' "$SID" | sha256sum | cut -c1-24)

jq -n --arg iss "$DID" --arg stu "$STU" --arg sid "did:dvc:student:$SUBJ" \
      --arg deg "$DEG" --arg gpa "$GPA" \
      --arg id "urn:uuid:$(cat /proc/sys/kernel/random/uuid)" '{
  "@context": ["https://www.w3.org/2018/credentials/v1"],
  id: $id,
  type: ["VerifiableCredential", "AcademicCertificate"],
  issuer: $iss,
  issuanceDate: (now | todate),
  credentialSubject: {id: $sid, name: $stu, degree: $deg, gpa: $gpa,
                      university: "Fenerbahce University"}}' > "$OUT"
ok "certificate created (unsigned): $OUT"
jq . "$OUT"
