# Use cases

```mermaid
flowchart LR
  family([Family / elderly person])
  caregiver([Caregiver])
  operator([Operator])
  admin([Admin])
  llm[[LLM via OpenRouter]]

  subgraph prontoBadante
    UC1(Fill in the guided request form)
    UC2(Open personal link, see request status)
    UC3(Ask to be called instead)
    UC4(Apply: profile, qualifications, skills, availability)
    UC5(Update availability)
    UC6(Review application: approve, reject, suspend)
    UC7(Verify a qualification in person)
    UC8(Confirm consent at first contact)
    UC9(Run matching, see top 3 with strengths and weaknesses)
    UC10(Choose a caregiver, add a note, send outcome)
    UC11(Record family answer and 30-day follow-up)
    UC12(Manage operator accounts)
    UC13(Tune scoring weights)
    UC14(Dashboard, audit log, LLM costs)
    UC15(Export or erase a person's data)
  end

  family --- UC1 & UC2 & UC3
  caregiver --- UC4 & UC5
  operator --- UC6 & UC7 & UC8 & UC9 & UC10 & UC11
  admin --- UC12 & UC13 & UC14 & UC15
  admin -. also .- UC9
  UC9 -.-> llm
```

Lanes: family = C, caregiver = B, operator = B/E, matching = D, admin and auth = A/E.
