# Data model (ER)

Mirrors `api/app/models/` and migration `0001`. **This is a contract.** No nationality,
religion or ethnicity fields exist anywhere (tested).

```mermaid
erDiagram
  users ||--o| caregivers : "account of"
  municipalities ||--o{ caregivers : "lives in"
  municipalities ||--o{ care_recipients : "lives in"
  caregivers ||--o{ caregiver_languages : speaks
  caregivers ||--o{ qualifications : holds
  qualifications ||--o| qualification_documents : "file of"
  caregivers ||--o{ caregiver_skills : has
  caregivers ||--o{ availabilities : offers
  users ||--o{ qualifications : "verified by"
  requesters ||--o{ care_recipients : "cares for"
  users ||--o{ remembered_devices : "skips the code on"
  requesters ||--o{ care_requests : submits
  care_recipients ||--o{ care_requests : "is subject of"
  users ||--o{ care_requests : "assigned operator"
  care_requests |o--o{ care_requests : "is replaced by"
  care_requests ||--o{ request_notes : "notes of the staff"
  users ||--o{ request_notes : writes
  care_requests ||--o{ matches : "has runs"
  scoring_weights ||--o{ matches : "weights used"
  matches ||--o{ match_scores : "everybody judged"
  caregivers ||--o{ match_scores : "compared as"
  matches ||--|{ match_candidates : "top 3"
  caregivers ||--o{ match_candidates : "proposed as"
  matches |o--o| match_candidates : "selected"
  matches ||--o{ llm_calls : logs
  users ||--o{ audit_logs : "actor"

  municipalities { string istat_code PK "6 digits" string name string province string cap float lat float lon }
  users { uuid id PK string email UK string password_hash "argon2" string role "admin|operator|caregiver" bool totp_enabled }
  caregivers { uuid id PK uuid user_id FK string first_name string last_name date birth_date string gender string municipality_code FK string street string house_number string postal_code float lat float lon int max_distance_km bool has_driving_license bool has_car bool ok_with_pets bool smoker string ccnl_level "CS|DS" text_array cooking_styles text_array diets_handled text bio string status "candidate|active|busy|suspended|rejected" }
  caregiver_languages { uuid caregiver_id PK string language PK "ISO 639-1" string level }
  qualifications { uuid id PK uuid caregiver_id FK string type string issuer date issued_on date expires_on uuid verified_by FK }
  qualification_documents { uuid id PK uuid qualification_id FK string content_type int size_bytes bytes content_encrypted timestamptz uploaded_at }
  caregiver_skills { uuid caregiver_id PK string skill PK int years_experience }
  availabilities { uuid id PK uuid caregiver_id FK string type "live_in|day|night|hourly" int_array weekdays time start_time time end_time date available_from date available_until }
  requesters { uuid id PK string first_name string last_name string email string relationship_to_recipient bool prefers_phone_call }
  care_recipients { uuid id PK uuid requester_id FK string first_name int birth_year string municipality_code FK string street string house_number string postal_code float lat float lon text_array functional_needs text_array languages text_array diet text religious_practices_to_respect bool pets_at_home }
  callback_requests { uuid id PK string first_name string phone UK "canonical, deleted after the call or 30 days" timestamptz created_at }
  phone_drafts { uuid id PK string phone UK "canonical" jsonb answers "deleted when completed or after 30 days" timestamptz created_at }
  care_requests { uuid id PK string status string care_type int_array weekdays date start_date date end_date bool private_room_available string intimate_care_gender_preference text free_text jsonb extracted timestamptz consent_declared_at timestamptz consent_confirmed_at timestamptz closed_at }
  request_notes { uuid id PK uuid author_id FK text text timestamptz created_at }
  scoring_weights { int version PK jsonb weights bool is_active }
  matches { uuid id PK uuid request_id FK string status string model string prompt_version int weights_version FK uuid selected_candidate_id FK string sent_channel text sent_note timestamptz family_accepted_at string outcome string follow_up_status }
  match_scores { uuid match_id PK uuid caregiver_id PK float distance_km int relevant_years jsonb scores }
  match_candidates { uuid id PK uuid match_id FK uuid caregiver_id FK int rank numeric score_percent jsonb criterion_scores jsonb strengths jsonb weaknesses }
  llm_calls { uuid id PK uuid match_id FK string purpose string model string prompt_version int input_tokens int output_tokens numeric cost_usd int latency_ms bool success }
  remembered_devices { uuid id PK uuid user_id FK string label timestamptz last_used_at timestamptz expires_at }
  past_outcomes { uuid id PK int year string care_type string outcome string follow_up_status int rank jsonb criterion_scores string model string prompt_version int weights_version }
  audit_logs { bigint id PK uuid actor_user_id FK string action string entity_type string entity_id }
  jobs { uuid id PK string kind jsonb payload string status int progress int attempts }
```
