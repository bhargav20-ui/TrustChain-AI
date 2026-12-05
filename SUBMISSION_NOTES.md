# SpectoV submission notes

## Project identity

- Project: TrustChain AI — Self-Auditing Decision Engine
- Track: AI
- Problem statement: SNH-AI-05
- Core promise: decisions can be inspected, challenged and improved using provenance-backed evidence and verified outcome feedback.

## SpectoV checklist

- [ ] Evidence used in every decision is visible.
- [ ] Source provenance is visible and included in JSON.
- [ ] Conflict detection is demonstrated.
- [ ] Confidence score and component formula are explained.
- [ ] Missing information is demonstrated.
- [ ] Evidence graph is shown.
- [ ] Machine-readable decision trace is downloaded/opened.
- [ ] Audit history is shown.
- [ ] Outcome feedback is recorded.
- [ ] False-positive / false-negative / unresolved-review attribution is explained.
- [ ] A later decision shows learned source reliability.

## FlytBase-aligned engineering evidence

- [ ] Application deployed to a publicly accessible, stable environment.
- [ ] Fresh-browser smoke test completed.
- [x] Synthetic benchmark report generated.
- [ ] Real pilot dataset and evaluation protocol documented separately from synthetic examples.
- [ ] Monitoring and operational events demonstrated.
- [x] Automated SQLite backup and restore verified.
- [ ] One failure/recovery scenario documented with the incident template.
- [ ] User feedback and operational lessons recorded, with consent.

## Important presentation language

Say “synthetic benchmark” when discussing the bundled evaluation. Say “heuristic confidence score,” not probability. Say “lexical conflict flag,” not semantic contradiction understanding. Say “deployment-ready package,” not “already in production,” until there is an actual live deployment. State which features were implemented by you and which AI tools assisted, according to the event's disclosure policy.


## Dynamic case entry
The Decision Studio starts with a blank case. The bundled vendor and release cases and benchmark records are synthetic fixtures for repeatable demos only. Users can enter arbitrary case subjects, questions, evidence claims, source names/references, free-text categories, and configurable policy gates, or import a JSON case.
