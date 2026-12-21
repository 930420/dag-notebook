# 00　Stakeholder interview record

**Option B · Graph-Based Experimenters’ Notebook**　|　Source: group document *系統分析問答*

The table summarizes the group’s interview notes in edited English. Wording has been condensed for clarity. The source gives no date or duration. Group decisions and later revisions, including unit handling and the deferral of history, are documented separately in [01_problem_brief.md](01_problem_brief.md).

| Q-ID | Question | Answer | Used in |
|---|---|---|---|
| Q01 | If the user deletes a branch, should the sub-branch be deleted too? | Sub-branch left. | D4, BR-09, UC-04 |
| Q02 | Who will be the primary user? Individual or groups? | Individual. | Actor, scope |
| Q03 | What experiments will the notebook be used for? Or all kinds of experiments? | Target for AI programs. | Scope, examples |
| Q04 | What kind of data should be recorded in this notebook? | Hyperparameters the user can create themselves. Name or others. Manual records. Link to graph. Note for key in. | BR-02, A1 |
| Q05 | Should the system have multiple projects, each with its own DAG? | One tree, one project. | BR-01, UC-01 |
| Q06 | What data type should experiment parameters have? | Text and numbers. | BR-02 |
| Q07 | Can an experiment be standalone, without any branch? | Yes. | BR-03, UC-02 1a |
| Q08 | Can the user edit existing connections between branch and sub-branch? | Yes. | UC-04 |
| Q09 | Should input data be fixed, or can the user edit parameters? | Yes. | D1, A2 |
| Q10 | Can a sub-branch connect to multiple branches? | Yes, it must be consistent. | BR-03, D2 |
| Q11 | Can a planned experiment change its status to completed? | Yes, it can reverse too. | §4 lifecycle |
| Q12 | What should happen with a duplicated experiment name or parameters? | Warning. | BR-05 |
| Q13 | Can an abandoned experiment be restarted? | Yes. | §4 lifecycle |
| Q14 | Should experiments be recorded automatically or input manually? | Manually. | Scope |
| Q15 | To reach completed, must all data be written or is one value enough? | The result needs to be filled. | D3, BR-07 |
| Q16 | Can the user edit the result or note of a completed experiment? | Change to planning and they can edit it. | D1, BR-08, A9 |
| Q17 | Should the system save automatically, or must the user save? | Auto save. | BR-12 |
| Q18 | Should the user write why they abandon an experiment? | No need. Each branch has a note. | §4 lifecycle |
| Q19 | What keywords will users enter to find an experiment (name, parameter, results, notes, status)? | Everything they can search. | BR-10, UC-05 |
| Q20 | What should the system do with contradictory experiments? | System can’t detect. | Scope |
| Q21 | Should the system show the difference between experiments? | Select nodes to compare. | BR-11, UC-06 |
| Q22 | Should results support other formats? | md files only. | §5 storage |
| Q23 | Should the system read input files from the user and draw the DAG? | Just keep the files. | Scope |
| Q24 | (Supplementary statement) | Input parameters should be of various types. | BR-02, A10 |
