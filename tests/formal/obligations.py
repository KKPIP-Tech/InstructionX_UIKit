# -*- coding: utf-8 -*-
"""独立复核的定理与已知反例清单。不能由受检源码自动更新，也不能用总数代替名称。"""

from collections import Counter


LAWS = {
    "History": ("init_bound step_bound reachable_bound undo_redo redo_undo append_discards_future "
                "reject_unchanged resize_each each_step each_trace repaired_path shrink_overflow reachable_overflow"),
    "Feed": ("init_inv step_inv all_prefixes stale_unchanged only_current_can_replace "
             "switch_discards_pending delivery_progress first_after_switch held_not_resubmitted "
             "no_hold reopen_keeps_still duplicate_policy reverse_frame"),
    "Hold": ("empty step_inv all_inputs at_most_once_per_press terminal_until_press late_release "
             "foreign_release successful_hold early_release intercept continue_halfway"),
    "Chart": ("rounded_bound column_iff in_range covered_once no_empty_column first last "
              "representative_inside bypass"),
    "Buffer": ("valid_empty valid_write valid_clear accounting clear_preserves_counters empty_write "
               "last_batch read_count short_batch partition"),
    "Store": ("own_content third_path abort_keeps_original missing_source consumed distinct_slots "
              "pending_survives shared_slot occupied_neighbor two_successes"),
    "Layout": ("only_integer numeric_compatible bool_collision fractional_collision "
               "accepted_progress nonprogress overshoot checked_iff reject_future finite_chain preserve_valid broken_is_local"),
    "Binding": "semantic_conflict independent recover disabled safe divergence",
    "Editor": ("exact_until residual conservation more_than_displayed later_line readonly bounded_edit "
               "full_when_covered undo_after_edit capped_edit cached_empty refresh_matches_button"),
    "Graph": ("exact_nodes exact_edges groups_survive keep_order closed idempotent "
              "no_change_preserves_future restore initial_valid"),
    "Time": ("to_pixel to_time anchor_preserved zoom_duration nonzero_speed freeze excluded_end "
             "empty_span negative_floor frame_interval signed_roundtrip"),
    "Transport": ("monotone later_wins repeat_ignored missing_preserves different_order "
                  "invalid_retry stale_rejected cleared consumed_once partial_update"),
    "Spatial": "paging slot_in_bounds page_in_bounds unique_pair exact_rows order chunks once rebase relative",
}

# 只承认已记录的输入。即使新的失败恰好具有相同名称，也不属于 --allow-known 的范围。
KNOWN = {
    "History": [
        ("history_limit", [[3], [1], [1], [3], [7, 1], [3]]),
        ("history_limit", [[3], [1], [2], [3], [7, 1], [3]]),
        ("history_limit", [[6], [2], [1], [1], [3], [3], [7, 2], [3]]),
    ],
    "Store": [
        ("adjacent_file", [[0, 0, 7], [5, 2]]),
        ("adjacent_file", [[0, 5, 7], [6, 9]]),
        ("overlapping_saves", [[1, 1], [2], [3], [4]]),
    ],
    "Layout": [
        ("boolean_version", [[0, 1], [1, 1], [0, 1]]),
        ("fractional_version", [[0, 1], [2, 1], [0, 1]]),
        ("migration_future", [[0, 1], [4, 2], [0, 1]]),
        ("overflow_version", [[0, 1], [3, 0], [0, 1]]),
        ("overflow_panel", [[0, 1], [6, 0], [0, 1]]),
    ],
    "Binding": [
        ("equivalent_shortcuts", [[0, 2], [1], [4], [2]]),
        ("equivalent_shortcuts", [[2, 1], [1], [3, 0], [3, 1], [2]]),
    ],
    "Editor": [
        ("search_count", [[0, 20001]]),
        ("search_lines", [[1, 2000, 1]]),
        ("replace_all", [[7, 20001], [3, 0], [4]]),
    ],
}


def check_laws(name, actual):
    expected = ["IX" + name + "." + key for key in LAWS[name].split()]
    if Counter(expected) != Counter(actual):
        raise ValueError(f"{name} 定理清单已变化，核对契约与证明范围")


# 每修复一项必须保留原始输入，且不得再以已知失败为它放行。
REPAIRED = {"history_limit", "equivalent_shortcuts", "overflow_panel", "boolean_version", "fractional_version", "migration_future", "overflow_version", "adjacent_file", "overlapping_saves"}


def check_known(name, cases):
    def identity(issue, events):
        return issue, tuple(map(tuple, events))

    baseline = KNOWN.get(name, [])
    required = Counter(tuple(map(tuple, events)) for _, events in baseline)
    if missing := required - Counter(tuple(map(tuple, row.events)) for row in cases):
        raise ValueError(f"{name} 回归输入变化，缺失 {missing}")
    expected = Counter(identity(key, events) for key, events in baseline if key not in REPAIRED)
    current = Counter(identity(row.defect, row.events) for row in cases if row.defect)
    if current != expected:
        raise ValueError(f"{name} 已知问题输入变化，新增 {current-expected}，缺失 {expected-current}")
