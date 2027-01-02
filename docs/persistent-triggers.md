# Persistent triggers and continuation

Persistent effects register declarative triggers for turn boundaries and confirmed movement. Automatic operations use the shared registry. Player saving throws and DM adjudications suspend a serializable execution frame. Submit the matching request through `submit_resolution` (`submit_check` or `submit_dm_adjudication`). Do not advance initiative or invent player rolls while suspended.

Turn tokens prevent duplicate trigger activation; resolution receipts protect completed identified requests. Area geometry remains DM-confirmed. Upgrade only with no active legacy effects or unresolved events; no migration is provided.
