# Competency question results

| ID | Area | Question | Result |
|---|---|---|---|
| CQ01 | schedule | Which visits in protocol v1 have a timing window, and what are the target day and window? | ✅ pass |
| CQ02 | schedule | Which visit is day 0 (the anchor) for each protocol version? | ✅ pass |
| CQ03 | schedule | Which activities are done at which visits (the schedule of activities grid)? | ✅ pass |
| CQ04 | forms | Which forms are expected at baseline, and which items on them are mandatory? | ✅ pass |
| CQ05 | forms | What values may be entered for 'vital signs performed'? | ✅ pass |
| CQ06 | design | Which arms and which epochs (by type) does the study have? | ✅ pass |
| CQ07 | design | Which protocol amendment replaces which version, and from when? | ✅ pass |
| CQ08 | subjects | Which subjects are in the study, with their site, arm and status? | ✅ pass |
| CQ09 | subjects | Which protocol version did each subject consent to, and when? | ✅ pass |
| CQ10 | visits | On which study day did each subject's visits happen? | ✅ pass |
| CQ11 | visits | Which visits fell outside their window, measured from the anchor visit? | ✅ pass |
| CQ12 | data | Which collected values are outside the item's plausible range? | ✅ pass |
| CQ13 | data | Which values were changed after entry, by whom and why? | ✅ pass |
| CQ14 | data | How many days did each closed query take to resolve? | ✅ pass |
| CQ15 | data | Which queries are still open, and on which item? | ✅ pass |
| CQ16 | deviations | Which protocol deviations were recorded, by subject and category? | ✅ pass |
| CQ17 | design | Which inclusion criteria and primary objectives does the study have? | ✅ pass |
| CQ18 | safety | Which adverse events did each subject have, how severe were they, and were they serious? | ✅ pass |
| CQ19 | safety | Which adverse events are treatment-emergent (started on or after day 0), by arm and causality? | ✅ pass |
| CQ20 | safety | How many days after the site became aware was each serious event first reported, and to whom? | ✅ pass |
| CQ21 | safety | Which serious events are suspected unexpected reactions (SUSARs), and why are they serious? | ✅ pass |
| CQ22 | deviations | Which important deviations were recorded, when were they resolved, and which adverse event are they about? | ✅ pass |
| CQ23 | safety | What was done with study drug because of an adverse event, and how did the event end? | ✅ pass |
| CQ24 | dosing | What should each arm be given under protocol v1? | ✅ pass |
| CQ25 | dosing | Was each dose given as planned, and if not, why? | ✅ pass |
| CQ26 | accountability | For each kit, how many units were dispensed, returned and used, over how many days? | ✅ pass |
| CQ27 | accountability | If a lot is recalled, which subjects received drug from it? | ✅ pass |
| CQ28 | accountability | Which kits were quarantined, where are they held, and when were they released? | ✅ pass |
| CQ29 | deviations | Which study-drug deviations concern which dose and kit? | ✅ pass |
| GAP03 | gap | Which schedule-of-activities items are billable to insurance versus paid by the sponsor? | ⚠️ not answerable: trial billing / coverage analysis is out of scope for this version (the RCM ontology is a separate project) |
| GAP04 | gap | Did each subject meet every eligibility criterion at screening? | ⚠️ not answerable: criteria are modelled, but subject-level eligibility assessments are not |
| GAP05 | gap | When is each active subject's next visit due, and how many visits are due this week across sites? | ⚠️ not answerable: answerable in Cypher (agent tool) but not as a static competency query; needs the as-of date and date arithmetic |

29/29 answerable questions pass; 3 documented gaps.
