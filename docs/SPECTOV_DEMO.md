# SpectoV judge walkthrough

1. In **Decision Studio**, turn on **Load a synthetic demo case**, select **Software release blocker**, and leave **Critical opposing evidence** set to **review**. The release fixture includes positive CI, staging and security signals and one weakly rated critical blocker.
2. Click **Evaluate and save audit trace**. Show **REVIEW**, zero overlap conflict flags, the confidence heuristic, and blocker ID **BLOCKER-QA** in the review reason. Point out the severity, source reference and decision weight.
3. Expand **Decision policy and review gates** and add a missing category such as `signoff`. Evaluate again to show the missing-information gate. Add the same **Claim key** to two opposing rows to show a potential conflict in the graph.
4. Open **Audit Explorer**, select a trace, and click **Replay saved decision**. Download its JSON and show the effective policy, normalized evidence, source snapshot, score breakdown and integrity digests.
5. In **Outcome Learning**, select a REVIEW trace and record **REJECT** with a synthetic verification source. Show the predicted and actual labels, unresolved-review attribution and source alignment. Evaluate another release case with the same sources to see updated effective reliability.
6. In **Evaluation Lab**, click **Run all benchmark cases**. Show the nine cases and distinguish decision accuracy, selective accuracy and coverage. Open **Monitoring** for database health, operational events and feedback counts. Close with **Method & Requirements**.
