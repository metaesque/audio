"""Interactive TTY speaker-resolution prompt and sample pager for audiox."""

from pathlib import Path
import sys
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from .SpeakerAuditor import SpeakerAuditor


class SpeakerInteractivePrompt:
    """Drives interactive unknown-speaker sample paging and resolution."""

    @staticmethod
    def formatItemHeader(item: Mapping[str, Any]) -> str:
        """Format the per-item header showing known speakers and hints."""
        hints = item.get("candidate_hints") or {}
        known = ", ".join(item.get("known_speakers") or ()) or "none"
        cand = ", ".join(hints.get("all_hints") or ()) or "none"
        return (
            f"\n=== {item['collection']}/{item['item_name']} ===\n"
            f"  Known Speakers : {known}\n"
            f"  Candidate Hints: {cand}"
        )

    @staticmethod
    def formatSampleLines(samples: Sequence[Mapping[str, Any]]) -> List[str]:
        """Format contextual exchange sample lines for interactive display."""
        lines: List[str] = []
        for ex in samples:
            lines.append(
                f"    [Turn {ex['occurrence_number']}/"
                f"{ex['total_occurrences']}]"
            )
            for row in ex["exchange"]:
                mark = ">>" if row["is_target"] else "  "
                lines.append(
                    f"      {mark} {row['timestamp']} "
                    f"{row['speaker']}: {row['text']}"
                )
        return lines

    @classmethod
    def promptSingleUnknown(
        cls,
        turns: Sequence[Mapping[str, Any]],
        unk: Mapping[str, Any],
        input_fn: Callable[[str], str],
        out: Any,
    ) -> Tuple[Optional[str], bool]:
        """Prompt interactively for one unknown speaker label with paging."""
        label = str(unk["label"])
        indices = list(unk.get("turn_indices") or ())
        print(
            f"\n  Unknown: {label} ({unk['turn_count']} turns, "
            f"{unk['word_count']} words, "
            f"{unk['first_timestamp']}..{unk['last_timestamp']})",
            file=out,
        )
        offset = 0
        batch_sz = SpeakerAuditor.DEFAULT_SAMPLE_LIMIT
        while True:
            samples = SpeakerAuditor.selectSampleExchanges(
                turns, indices, limit=batch_sz, offset=offset
            )
            if samples:
                for line in cls.formatSampleLines(samples):
                    print(line, file=out)
                offset += len(samples)
            elif offset > 0:
                print("    (No additional sample turns remaining.)", file=out)
            try:
                raw_ans = input_fn(
                    f"  Resolve '{label}' -> canonical name "
                    "([m]ore, [s]kip, [q]uit): "
                )
            except EOFError:
                return None, True
            ans = str(raw_ans or "").strip()
            low = ans.lower()
            if not ans or low in ("s", "skip"):
                return None, False
            if low in ("q", "quit"):
                return None, True
            if low in ("m", "more"):
                continue
            canon = SpeakerAuditor.canonicalizeName(ans)
            if canon and not SpeakerAuditor.isUnknownSpeaker(canon):
                return canon, False
            print(
                "    Enter a real canonical speaker name, 'more', or 'skip'.",
                file=out,
            )

    @classmethod
    def runInteractive(
        cls,
        patcher: Any,
        project_name: str = SpeakerAuditor.DEFAULT_PROJECT,
        collections: Optional[Sequence[str]] = None,
        audiox_root: Optional[Path] = None,
        input_fn: Callable[[str], str] = input,
        out_stream: Any = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Interactively resolve unknown speakers across flagged meetings."""
        out = out_stream if out_stream is not None else sys.stdout
        report = patcher.auditor.auditCollections(
            project_name=project_name,
            collections=collections,
            audiox_root=audiox_root,
        )
        patched_items: List[Dict[str, Any]] = []
        outputs: List[str] = []
        total_turns = 0
        halted = False

        for item in report.get("flagged_items") or ():
            item_dir = patcher.paths.projects_root / str(item["item_dir_rel"])
            tr_txt = (item_dir / "transcript.md").read_text(
                encoding="utf-8", errors="replace"
            )
            turns = SpeakerAuditor.parseTranscriptTurns(tr_txt)
            print(cls.formatItemHeader(item), file=out)
            item_map: Dict[str, str] = {}
            for unk in item.get("unknown_speakers") or ():
                resolved, quit_now = cls.promptSingleUnknown(
                    turns, unk, input_fn, out
                )
                if resolved:
                    item_map[str(unk["label"])] = resolved
                if quit_now:
                    halted = True
                    break
            if item_map:
                res = patcher.patchItem(item_dir, item_map, dry_run=dry_run)
                if res["changed"]:
                    patched_items.append(res)
                    total_turns += int(res["turn_replacements"])
                    outputs.extend(res["outputs"])
            if halted:
                break

        return {
            "project": project_name,
            "collections": report["collections"],
            "dry_run": dry_run,
            "halted": halted,
            "flagged_before": report["flagged_item_count"],
            "patched_item_count": len(patched_items),
            "total_turn_replacements": total_turns,
            "items": patched_items,
            "outputs": list(dict.fromkeys(outputs)),
        }
