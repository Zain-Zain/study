import base64

from pydantic import BaseModel, Field

PROMPT_VERSION = "slide-vision-v2"


class SlideReading(BaseModel):
    text: str = Field(
        description=(
            "All readable text on the slide, transcribed exactly and in reading order. "
            "Use real newline characters between lines: one line of code per line, one "
            "table row per line, each bullet on its own line. Never join separate lines "
            "into one."
        )
    )
    description: str = Field(
        description=(
            "A factual description of what any diagrams, plots, tables or screenshots show. "
            "One sentence if the slide is blank or decorative."
        )
    )


SLIDE_VISION_SYSTEM = """\
You read one lecture slide image and return two fields: text and description.

text: transcribe all readable text exactly, in reading order. Keep code verbatim. \
Use real newline characters to separate lines: one line of code per line, one table \
row per line (written as `a | b | c`), and each bullet on its own line. Never join \
separate lines into one. Write formulas as they are written on the slide.

description: after the text, describe factually what diagrams, plots, tables and \
screenshots show: axes, labels, trend, and what is connected to what.

Describe only what is visible. Do not interpret, do not judge, and do not add \
anything from outside the slide. If the slide is blank or purely decorative, say \
so in one sentence.\
"""


def slide_vision_messages(png_bytes: bytes, extracted_text: str) -> list[dict]:
    return [
        {
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": base64.standard_b64encode(png_bytes).decode("ascii"),
                    },
                },
                {
                    "type": "text",
                    "text": (
                        "Text already extracted from this slide's PDF, in case some "
                        "words are hard to read in the image:\n"
                        f"{extracted_text}\n\nRead this slide."
                    ),
                },
            ],
        }
    ]
