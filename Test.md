# Test documentation

## Install and run

Use Python 3.11+ from the project root:

```bash
python -m pip install -r requirements.txt
python -m pytest -q
```

## Test plan mapping

Mappings are derived from docstrings beginning with `Verifies TC-xx` or `Verifies TI-xx` in `tests/` and `tests_infrastructure/`.

| Test ID | Status | Test file(s) | Test function(s) |
|---|---|---|---|
| TC-01 | Implemented | `tests/test_graph.py` | `test_create_project_and_nodes_ids` |
| TC-02 | Implemented | `tests/test_service.py` | `test_create_project_rejects_existing_tc02` |
| TC-03 | Implemented | `tests/test_service.py` | `test_restore_and_open_project_tc03` |
| TC-04 | Implemented | `tests/test_test_plan_coverage.py` | `test_tc04_restore_isolates_cycle_project` |
| TC-05 | Implemented | `tests/test_test_plan_coverage.py` | `test_tc05_restore_empty_repository` |
| TC-06 | Implemented | `tests/test_graph.py`<br>`tests/test_node.py` | `test_create_project_and_nodes_ids`<br>`test_node_constructor_defaults` |
| TC-07 | Implemented | `tests/test_test_plan_coverage.py` | `test_tc07_create_node_rejects_invalid_entries` |
| TC-08 | Implemented | `tests/test_service.py`<br>`tests/test_test_plan_coverage.py` | `test_create_branch_update_return_receipts_and_warnings`<br>`test_tc08_branch_fixture_details_and_warnings` |
| TC-09 | Implemented | `tests/test_graph.py` | `test_branch_requires_source_in_parent_ids` |
| TC-10 | Implemented | `tests/test_graph.py`<br>`tests/test_node.py` | `test_branch_copies_once_then_overrides`<br>`test_branch_child_copies_parameters_and_overrides` |
| TC-11 | Implemented | `tests/test_graph.py`<br>`tests/test_service.py` | `test_duplicate_detection`<br>`test_create_branch_update_return_receipts_and_warnings` |
| TC-12 | Implemented | `tests/test_graph.py`<br>`tests/test_service.py` | `test_suggest_keys`<br>`test_search_compare_suggest_delegate` |
| TC-13 | Implemented | `tests/test_node.py`<br>`tests/test_service.py` | `test_complete_stores_units_and_clears_drafts`<br>`test_change_status_mapping_and_guards` |
| TC-14 | Implemented | `tests/test_service.py` | `test_change_status_mapping_and_guards` |
| TC-15 | Implemented | `tests/test_node.py` | `test_complete_requires_finite_numeric_metric_g1` |
| TC-16 | Implemented | `tests/test_node.py`<br>`tests/test_node.py`<br>`tests/test_service.py` | `test_start_only_from_planned`<br>`test_complete_only_from_planned_or_in_progress`<br>`test_change_status_mapping_and_guards` |
| TC-17 | Implemented | `tests/test_node.py` | `test_read_only_nodes_reject_content_updates_g2` |
| TC-18 | Implemented | `tests/test_node.py` | `test_reopen_completed_moves_results_to_drafts_and_keeps_lock` |
| TC-19 | Implemented | `tests/test_node.py` | `test_g4_parameter_change_clears_draft_requires_confirmation` |
| TC-20 | Implemented | `tests/test_node.py` | `test_abandon_and_reopen_preserve_drafts` |
| TC-21 | Implemented | `tests/test_graph.py` | `test_add_link_dashed_and_label` |
| TC-22 | Implemented | `tests/test_graph.py` | `test_add_link_rejects_cycle_self_duplicate_and_missing` |
| TC-23 | Implemented | `tests/test_graph.py` | `test_remove_link_and_relink_stays_dashed` |
| TC-24 | Implemented | `tests/test_graph.py`<br>`tests/test_service.py` | `test_delete_preview_and_delete_promotes_solid_child`<br>`test_delete_requires_confirmation_and_preview` |
| TC-25 | Implemented | `tests/test_graph.py` | `test_add_link_rejects_cycle_self_duplicate_and_missing` |
| TC-26 | Implemented | `tests/test_graph.py` | `test_set_link_label_rules` |
| TC-27 | Implemented | `tests/test_search_compare.py`<br>`tests/test_service.py` | `test_search_main_tc27`<br>`test_search_compare_suggest_delegate` |
| TC-28 | Implemented | `tests/test_search_compare.py` | `test_search_query_validation_tc28` |
| TC-29 | Implemented | `tests/test_search_compare.py`<br>`tests/test_service.py` | `test_compare_tc29`<br>`test_search_compare_suggest_delegate` |
| TC-30 | Implemented | `tests/test_search_compare.py`<br>`tests/test_service.py` | `test_compare_rejects_invalid_selection_tc30`<br>`test_compare_missing_entity_raises` |
| TC-31 | Implemented | `tests/test_search_compare.py` | `test_compare_value_types_tc31` |
| TC-32 | Implemented | `tests/test_search_compare.py` | `test_changes_tc32` |
| TC-33 | Implemented | `tests/test_test_plan_coverage.py` | `test_tc33_project_notes_do_not_leak_into_nodes_or_search` |
| TC-34 | Implemented | `tests/test_service.py` | `test_failed_save_does_not_publish_candidate` |
| TC-35 | Implemented | `tests/test_service.py`<br>`tests/test_test_plan_coverage.py` | `test_link_label_delete_and_timestamps_saved`<br>`test_tc35_read_only_calls_do_not_save` |
| TC-36 | Implemented | `tests/test_node.py`<br>`tests/test_node.py` | `test_to_from_record_round_trip`<br>`test_from_record_rejects_invalid_shapes` |
| TC-37 | Deferred (D6) | — | — |
| TC-38 | Deferred (D6) | — | — |
| TC-39 | Implemented | `tests/test_graph.py`<br>`tests/test_search_compare.py` | `test_suggest_units`<br>`test_br20_suggest_units_empty_prefix_lists_all_candidates` |
| TC-40 | Implemented | `tests/test_search_compare.py` | `test_compare_mixed_units_tc40` |
| TC-41 | Implemented | `tests/test_search_compare.py` | `test_compare_missing_unit_and_percent_tc41` |
| TC-42 | Implemented | `tests/test_node.py`<br>`tests/test_node.py`<br>`tests/test_node.py` | `test_complete_stores_units_and_clears_drafts`<br>`test_complete_rejects_invalid_unit_mappings`<br>`test_cannot_supply_draft_units_for_non_numeric_or_missing` |
| TC-43 | Implemented | `tests/test_node.py` | `test_reopen_completed_moves_results_to_drafts_and_keeps_lock` |
| TC-44 | Implemented | `tests/test_graph.py`<br>`tests/test_service.py`<br>`tests/test_service.py` | `test_copy_is_deep`<br>`test_inspect_and_graph_summary_are_detached_tc44`<br>`test_service_returns_detached_node_from_change_status_tc44` |
| TC-45 | Implemented | `tests/test_search_compare.py` | `test_search_unit_selector_tc45` |
| TC-46 | Implemented | `tests/test_service.py`<br>`tests/test_test_plan_coverage.py` | `test_link_label_delete_and_timestamps_saved`<br>`test_tc46_full_core_workflow` |
| TC-47 | Implemented | `tests/test_search_compare.py` | `test_compare_unfinished_missing_nonnumeric_tc47` |
| TC-48 | Implemented | `tests/test_service.py`<br>`tests/test_service.py` | `test_create_project_reserves_isolated_id_tc48`<br>`test_failed_save_with_isolation_blocks_project` |
| TI-01 | Implemented | `tests_infrastructure/test_markdown_repository.py` | `test_ti01_round_trip_preserves_records_and_rebuilds_edges`<br>`test_saved_yaml_has_no_anchors_or_aliases_for_equal_timestamps` |
| TI-02 | Implemented | `tests_infrastructure/test_markdown_repository.py` | `test_ti02_duplicate_yaml_key_is_reported_and_project_isolated` |
| TI-03 | Implemented | `tests_infrastructure/test_markdown_repository.py` | `test_ti03_filename_id_mismatch_is_reported` |
| TI-04 | Implemented | `tests_infrastructure/test_markdown_repository.py` | `test_ti04_write_failure_restores_original_files` |
| TI-05 | Implemented | `tests_infrastructure/test_markdown_repository.py` | `test_ti05_missing_root_reports_empty_project_list` |
| TI-06 | Deferred (D6) | — | — |
| TI-07 | Implemented | `tests_infrastructure/test_markdown_repository.py` | `test_ti07_units_round_trip_and_missing_legacy_units_are_unspecified` |
| TI-08 | Implemented | `tests_infrastructure/test_markdown_repository.py` | `test_ti08_corruption_isolated_with_project_file_and_cause` |
| TI-09 | Implemented | `tests_infrastructure/test_markdown_repository.py` | `test_ti09_failed_rollback_leaves_marker_and_blocks_project` |
| TI-10 | Implemented | `tests_infrastructure/test_markdown_repository.py` | `test_ti10_deleted_source_does_not_create_automatic_baseline` |

## Issues found by manual UI testing

- Storage path: UI wired repository to `data/` instead of `data/projects/`; fixed to `Path("data") / "projects"` so files save under `data/projects/<project_id>/`.
- YAML aliases: equal timestamps could be emitted as YAML anchors/aliases (`&id001`/`*id001`); fixed with a `SafeDumper` subclass that disables aliases.
- Unit dropdown not refreshing: domain `suggest_units` already returned candidates for an empty prefix (BR-20), but the NiceGUI select options were not pushed to the browser; fixed by refreshing options on Result-key change and calling `update()`.

## Mutation guard check

Disabling "raise CycleDetectedError" in `src/domain/graph.py` made `test_add_link_rejects_cycle_self_duplicate_and_missing` in `tests/test_graph.py` fail with "DID NOT RAISE CycleDetectedError", and restoring it returned all tests to passing.

## Final test run

`python -m pytest -q`: **77 passed**
