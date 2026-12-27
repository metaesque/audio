# AudioX Chunk Transcription Prompt Templates

## Wave Brief

# AudioX Verbatim Chunk Transcription Brief: {{ITEM_NAME}}

- **Natural Playback Timestamps:** Transcribe each attached M4A audio chunk
  using its own natural player timeline starting at [00:00]. Do not perform
  mental master-clock offset addition across parts; Python shifts chunk-local
  timestamps into canonical master recording time automatically.
- **Turn Format and Diarization:** Format every spoken turn on its own line as
  [MM:SS] Speaker Name: verbatim speech (using [HH:MM:SS] only if a single
  audio chunk exceeds 59:59). Resolve full canonical speaker names and domain
  terminology from attached context pack {{CONTEXT_PACK_NAME}}.
- **Verbatim Completeness:** Transcribe every substantive exchange from start
  to finish of the attached clip without summarizing, paraphrasing, or skipping
  middle minutes. Append [END OF CHUNK] on the final line only when trailing
  audio contains no further speech.
- **Mode B File Output:** Emit strictly one Mode B FILE block targeting the
  exact workspace-relative Markdown path requested in the batch prompt with
  zero commentary outside the capture fence.
{{EXTRA_WAVE_SECTIONS}}

## Chunk Batch Prompt

{{GEAR_PREFIX}}Transcribe attached audio {{PART_LABEL}} verbatim from start to finish.
- **Context:** Reference attached {{CONTEXT_PACK_NAME}} for the verified speaker roster, nomenclature rules, and domain glossary.{{RESTAURANT_LINE}}
- **Timestamps:** Use natural clip playback time starting at [00:00] across {{CHECKPOINTS_LINE}} formatted as [MM:SS] Speaker Name: verbatim speech (zero master offset arithmetic).{{PREV_CARRY_BLOCK}}
- **Output:** Emit ONLY one Mode B [FILE:{{TARGET_MD_REL}}] ... [/FILE:{{TARGET_MD_REL}}] block (append [END OF CHUNK] if trailing audio is silent).

## Mid-Chunk Continuation

{{GEAR_PREFIX}}Continue verbatim transcription of attached {{PART_LABEL}} from clip playback {{CLIP_LAST_MMSS}} through {{CLIP_END_MMSS}} ({{REMAINING_SECS}}s remaining).
- **Timestamps:** Keep natural clip playback time starting from {{CLIP_LAST_MMSS}} formatted as [MM:SS] Speaker Name: verbatim speech.{{ROSTER_LINE}}{{LAST_TAIL_BLOCK}}
- **Output:** Emit ONLY one Mode B [FILE:{{TARGET_MD_REL}}] ... [/FILE:{{TARGET_MD_REL}}] block (append [END OF CHUNK] if trailing audio is silent).
