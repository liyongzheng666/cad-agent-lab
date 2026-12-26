#!/usr/bin/env python3
"""Parasolid PK numeric token & error-code registry (stdlib only).

Provides verified Siemens Parasolid PK enum token decoding and PK_ERROR code
decoding for PK_DEBUG XML traces, plus an importer that parses official
Parasolid SDK C headers into a local JSON override once the SDK is configured.

Usage:
  python3 pk_token_registry.py lookup 21040 18391 22065 21450
  python3 pk_token_registry.py import-headers /path/to/parasolid/include \
      --out ~/.config/cad-geometry-modeling/pk_tokens.json
"""
import argparse
import json
import os
import re
from typing import Dict, Optional, Tuple

DEFAULT_LOCAL_REGISTRY = os.path.expanduser(
    "~/.config/cad-geometry-modeling/pk_tokens.json"
)

# Verified Parasolid PK enum / class / option tokens (Siemens PK Token Codes).
# Only verified entries are included here; unmapped codes stay raw integers
# until enriched via `import-headers` with an official Parasolid SDK.
BUILTIN_TOKENS: Dict[int, str] = {
    # PK_CLASS_*
    1000: "PK_CLASS_entity",
    1001: "PK_CLASS_geom",
    1002: "PK_CLASS_topol",
    2002: "PK_CLASS_curve",
    2003: "PK_CLASS_surf",
    2501: "PK_CLASS_point",
    3001: "PK_CLASS_line",
    3002: "PK_CLASS_circle",
    3003: "PK_CLASS_ellipse",
    3004: "PK_CLASS_bcurve",
    3005: "PK_CLASS_icurve",
    3006: "PK_CLASS_fcurve",
    3007: "PK_CLASS_spcurve",
    3008: "PK_CLASS_trcurve",
    3009: "PK_CLASS_cpcurve",
    4001: "PK_CLASS_plane",
    4002: "PK_CLASS_cyl",
    4003: "PK_CLASS_cone",
    4004: "PK_CLASS_sphere",
    4005: "PK_CLASS_torus",
    4006: "PK_CLASS_blendsf",
    4007: "PK_CLASS_bsurf",
    4008: "PK_CLASS_offset",
    4009: "PK_CLASS_fsurf",
    4010: "PK_CLASS_swept",
    4011: "PK_CLASS_spun",
    5001: "PK_CLASS_vertex",
    5002: "PK_CLASS_edge",
    5003: "PK_CLASS_loop",
    5004: "PK_CLASS_face",
    5005: "PK_CLASS_shell",
    5006: "PK_CLASS_body",
    5010: "PK_CLASS_fin",
    5011: "PK_CLASS_region",
    5012: "PK_CLASS_part",
    # PK_LOOP_type_*
    5412: "PK_LOOP_type_outer_c",
    # PK_BODY_type_*
    5601: "PK_BODY_type_solid_c",
    5602: "PK_BODY_type_sheet_c",
    5603: "PK_BODY_type_minimum_c",
    5604: "PK_BODY_type_wire_c",
    5605: "PK_BODY_type_general_c",
    5606: "PK_BODY_type_empty_c",
    5607: "PK_BODY_type_unspecified_c",
    # PK_mass_*
    14004: "PK_mass_m_of_i_c",
    # PK_BB_event_* & PK_BB_status_*
    14401: "PK_BB_event_create_c",
    14402: "PK_BB_event_delete_c",
    14403: "PK_BB_event_change_c",
    14501: "PK_BB_status_off_c",
    14502: "PK_BB_status_on_c",
    # PK_boolean_*
    15901: "PK_boolean_intersect_c",
    15902: "PK_boolean_subtract_c",
    15903: "PK_boolean_unite_c",
    # PK_blend_fault_*
    16061: "PK_blend_fault_edge_c",
    18391: "PK_blend_fault_no_fault_c",
    # PK_blend_* (set_blend_constant / fix_blends)
    18400: "PK_blend_type_no_c",
    18410: "PK_blend_propagate_c",
    18420: "PK_blend_vary_smooth_c",
    18440: "PK_blend_ov_smooth_no_c",
    18441: "PK_blend_ov_smooth_diff_c",
    18442: "PK_blend_ov_smooth_any_c",
    18451: "PK_blend_ov_cliff_diff_c",
    18460: "PK_blend_ov_cliff_end_no_c",
    18470: "PK_blend_ov_notch_no_c",
    18471: "PK_blend_ov_notch_yes_c",
    # PK_thread_*
    21011: "PK_thread_per_processor_c",
    21012: "PK_thread_absolute_c",
    # PK_blend_check_*
    21040: "PK_blend_check_su_X_no_c",
    21041: "PK_blend_check_su_X_not_bsurf_c",
    21042: "PK_blend_check_su_X_yes_c",
    21050: "PK_blend_check_fa_no_c",
    21051: "PK_blend_check_fa_yes_c",
    21060: "PK_blend_check_fa_fa_no_c",
    21061: "PK_blend_check_fa_fa_yes_c",
    # PK_local_status_*
    21450: "PK_local_status_ok_c",
    # PK_blend_transfer_*
    21771: "PK_blend_transfer_topol_yes_c",
    # PK_FACE_change_type_*
    22061: "PK_FACE_change_type_offset_c",
    22062: "PK_FACE_change_type_taper_c",
    22063: "PK_FACE_change_type_transform_c",
    22065: "PK_FACE_change_type_blend_c",
    # PK_blend_xs_shape_*
    22201: "PK_blend_xs_shape_conic_c",
    # PK_blend_identify_*
    22240: "PK_blend_identify_within_c",
    22244: "PK_blend_identify_dependent_c",
    # PK_EDGE_convexity_*
    23590: "PK_EDGE_convexity_smooth_flat_c",
}

# Verified Parasolid PK_ERROR_* numeric codes.
BUILTIN_ERRORS: Dict[int, str] = {
    0: "PK_ERROR_no_errors",
    1: "PK_ERROR_bad_angle",
    2: "PK_ERROR_buffer_overflow",
    10: "PK_ERROR_wrong_entity",
    13: "PK_ERROR_not_unique",
    14: "PK_ERROR_distance_lt_0",
    15: "PK_ERROR_distance_le_0",
    19: "PK_ERROR_not_found",
    22: "PK_ERROR_not_an_entity",
    29: "PK_ERROR_bad_index",
    30: "PK_ERROR_bad_type",
    39: "PK_ERROR_bad_value",
    58: "PK_ERROR_not_in_same_part",
    67: "PK_ERROR_still_referenced",
    79: "PK_ERROR_empty_list",
    80: "PK_ERROR_not_a_list",
    5014: "PK_ERROR_field_of_wrong_type",
    5022: "PK_ERROR_o_t_version_unknown",
    5043: "PK_ERROR_o_t_version_incorrect",
    5064: "PK_ERROR_not_general",
}

# Integer argument names that are counts, tags, versions, or raw payloads
# and MUST NOT be decoded as PK enum tokens.
NON_ENUM_FIELD_NAMES = {
    "o_t_version",
    "version",
    "behaviour_value",
    "funcindex",
    "nodeid",
    "ps_tag",
    "tag",
    "tag_limit",
    "attdef",
    "field_no",
    "option",  # PK_SESSION_set_software_option uses internal 42xx/46xx IDs
    "index",
    "count",
    "size",
    "length",
    "degree",
    "order",
    "dimension",
    "n_threads",
    "seed",
    "id",
    "identifier",
    "user_field",
}

NON_ENUM_PREFIXES = ("n_", "ints[", "original_topols[", "map_array[", "user_fields[")
ERROR_FIELD_NAMES = ("error", "err", "error_code", "pk_error", "return_code")
NON_ENUM_FUNCTIONS = {
    "PK_ATTRIB_ask_ints",
    "PK_ATTRIB_set_ints",
    "PK_SESSION_set_software_option",
    "PK_SESSION_ask_software_option",
    "PK_SESSION_set_tag_limit",
    "PK_PARTITION_make_pmark",
    "PK_PMARK_ask_identifier",
    "PK_ENTITY_ask_identifier",
}


class TokenRegistry:
    """Lookup table combining built-in verified tokens + optional SDK-generated JSON."""

    def __init__(self, extra_path: Optional[str] = None):
        self.tokens: Dict[int, str] = dict(BUILTIN_TOKENS)
        self.errors: Dict[int, str] = dict(BUILTIN_ERRORS)
        self.source_label = "builtin"

        candidates = []
        if extra_path:
            candidates.append(extra_path)
        env_path = os.environ.get("PK_TOKENS_JSON")
        if env_path:
            candidates.append(env_path)
        if os.path.isfile(DEFAULT_LOCAL_REGISTRY):
            candidates.append(DEFAULT_LOCAL_REGISTRY)

        for path in candidates:
            if path and os.path.isfile(path):
                self._load_json(path)
                break

    def _load_json(self, path: str) -> None:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        for k, v in data.get("tokens", {}).items():
            try:
                self.tokens[int(k)] = str(v)
            except (TypeError, ValueError):
                pass
        for k, v in data.get("errors", {}).items():
            try:
                self.errors[int(k)] = str(v)
            except (TypeError, ValueError):
                pass
        self.source_label = f"builtin+{os.path.basename(path)}"

    def is_non_enum_field(self, field_name: str, fn_name: str = "") -> bool:
        if fn_name in NON_ENUM_FUNCTIONS:
            return True
        leaf = field_name.rsplit(".", 1)[-1].lower()
        if leaf in NON_ENUM_FIELD_NAMES:
            return True
        for pref in NON_ENUM_PREFIXES:
            if leaf.startswith(pref):
                return True
        return False

    def decode(
        self,
        raw_value: object,
        field_name: str = "",
        fn_name: str = "",
    ) -> Optional[str]:
        if raw_value is None:
            return None
        s = str(raw_value).strip()
        if not re.fullmatch(r"-?\d+", s):
            return None
        val = int(s)

        leaf = field_name.rsplit(".", 1)[-1].lower()
        if leaf in ERROR_FIELD_NAMES:
            return self.errors.get(val)
        if self.is_non_enum_field(field_name, fn_name):
            return None
        return self.tokens.get(val)

    def format_value(
        self,
        raw_value: object,
        field_name: str = "",
        fn_name: str = "",
    ) -> str:
        s = str(raw_value).strip()
        sym = self.decode(s, field_name=field_name, fn_name=fn_name)
        return f"{s} ({sym})" if sym else s


def import_sdk_headers(header_dir: str) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Parse official Parasolid SDK C headers (.h) or TSV files into token/error dicts."""
    tokens: Dict[str, str] = {}
    errors: Dict[str, str] = {}
    re_define = re.compile(
        r"^\s*#define\s+(PK_[A-Za-z0-9_]+)\s+\(?\s*(?:PK_[A-Za-z0-9_]+\s*\)\s*)?(\d+)\s*\)?"
    )
    re_enum = re.compile(r"\b(PK_[A-Za-z0-9_]+)\s*=\s*(\d+)\b")
    re_tsv = re.compile(r"^(PK_[A-Za-z0-9_]+)\s+(\d+)\b")

    paths = []
    if os.path.isfile(header_dir):
        paths.append(header_dir)
    else:
        for root, _, files in os.walk(header_dir):
            for fn in sorted(files):
                if fn.lower().endswith((".h", ".tsv", ".txt")):
                    paths.append(os.path.join(root, fn))

    for p in paths:
        with open(p, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                for rx in (re_define, re_enum, re_tsv):
                    for m in rx.finditer(line):
                        name, num = m.group(1), m.group(2)
                        if name.startswith("PK_ERROR_"):
                            errors[num] = name
                        elif name.endswith("_c") or name.startswith("PK_CLASS_"):
                            tokens[num] = name
    return tokens, errors


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Parasolid PK numeric token registry & official SDK header importer."
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_lu = sub.add_parser("lookup", help="Look up numeric PK token or error codes.")
    p_lu.add_argument("codes", nargs="+", type=int)
    p_lu.add_argument("--tokens", default=None, help="Optional extra JSON token file.")
    p_lu.add_argument("--error", action="store_true", help="Look up in PK_ERROR table.")

    p_imp = sub.add_parser(
        "import-headers",
        help="Import official Parasolid SDK C headers (.h) or TSV into a local JSON registry.",
    )
    p_imp.add_argument("source", help="Directory or file containing official headers/TSV.")
    p_imp.add_argument("--out", default=DEFAULT_LOCAL_REGISTRY)

    p_st = sub.add_parser("stats", help="Show registry coverage stats.")
    p_st.add_argument("--tokens", default=None)

    args = ap.parse_args()
    if args.cmd == "lookup":
        reg = TokenRegistry(args.tokens)
        for c in args.codes:
            sym = reg.errors.get(c) if args.error else reg.tokens.get(c)
            print(f"{c} -> {sym or '<unmapped>'}")
    elif args.cmd == "import-headers":
        tokens, errors = import_sdk_headers(args.source)
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        payload = {
            "source": os.path.basename(os.path.abspath(args.source)),
            "token_count": len(tokens),
            "error_count": len(errors),
            "tokens": tokens,
            "errors": errors,
        }
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2, sort_keys=True)
        print(
            json.dumps(
                {
                    "out": args.out,
                    "tokens_imported": len(tokens),
                    "errors_imported": len(errors),
                },
                ensure_ascii=False,
            )
        )
    elif args.cmd == "stats":
        reg = TokenRegistry(args.tokens)
        print(
            json.dumps(
                {
                    "source": reg.source_label,
                    "tokens": len(reg.tokens),
                    "errors": len(reg.errors),
                },
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
