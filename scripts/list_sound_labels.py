"""Print AudioSet labels from the AST model that matter for a workspace (no audio is recorded)."""

from transformers import AutoConfig

KEYWORDS = [
    "speech", "speak", "conversation", "narration", "whisper", "typ", "keyboard", "click",
    "walk", "footstep", "run", "shuffle", "door", "knock", "tap", "slam", "squeak", "drawer",
    "cupboard", "silence", "noise", "static", "hum", "buzz", "music", "fan",
    "air conditioning", "writing", "cough", "sneeze", "breath", "laugh", "telephone",
    "ringtone", "chair", "mouse",
]  # fmt: skip

config = AutoConfig.from_pretrained("MIT/ast-finetuned-audioset-10-10-0.4593")
labels = [config.id2label[i] for i in range(len(config.id2label))]
print(f"{len(labels)} labels")
for label in labels:
    if any(k in label.lower() for k in KEYWORDS):
        print(" ", label)
