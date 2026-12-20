import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Callable, List, Optional, TypeVar

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("andaaz-se")

F = TypeVar("F", bound=Callable)

try:
    from strands import Agent, tool

    STRANDS_AVAILABLE = True
except ImportError:
    Agent = None  # type: ignore[assignment,misc]
    STRANDS_AVAILABLE = False

    def tool(func: F) -> F:  # type: ignore[no-redef]
        return func


app = FastAPI(
    title="Andaaz Se API",
    description="Turn Nani's spoken winter recipes into structured, beginner-friendly step-by-step guides using AWS Strands Agents.",
    version="1.0.0",
)

allowed_origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
extra_origin = os.getenv("FRONTEND_ORIGIN", "").strip().rstrip("/")
if extra_origin and extra_origin not in allowed_origins:
    allowed_origins.append(extra_origin)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Strict Pydantic Models
# ---------------------------------------------------------------------------


class Ingredient(BaseModel):
    item: str = Field(..., description="Standardized ingredient name")
    raw_phrase: str = Field(..., description="Original spoken Hinglish/English phrase")
    estimated_amount: str = Field(..., description="Concrete measured quantity scaled to target servings")
    confidence_note: str = Field(..., description="Short note explaining the estimation heuristic")


class RecipeStep(BaseModel):
    step_number: int = Field(..., ge=1)
    title: str
    action: str
    visual_cue: str = Field(..., description="Clear visual/sensory doneness signal for beginners")
    original_cue: str = Field(..., description="Original Hinglish/English sensory phrase preserved verbatim")
    duration_minutes: int = Field(..., ge=1)


class RecipeResponse(BaseModel):
    dish_name: str
    servings: int
    prep_summary: str
    ingredients: List[Ingredient]
    steps: List[RecipeStep]
    nani_tips: List[str]
    engine_used: str
    saved_s3_key: Optional[str] = None


class RecipeRequest(BaseModel):
    transcript: str = Field(
        ...,
        min_length=10,
        max_length=15000,
        description="Spoken Hinglish or English recipe transcript",
    )
    dish_name: str = Field(
        ...,
        min_length=2,
        max_length=120,
        description="Name of the winter dish",
    )
    servings: int = Field(..., ge=1, le=32, description="Target number of servings")

    @field_validator("transcript", "dish_name", mode="before")
    @classmethod
    def strip_whitespace(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


# ---------------------------------------------------------------------------
# AWS Strands Custom Tool
# ---------------------------------------------------------------------------


@tool
def scale_portion_factor(base_servings: int, target_servings: int) -> float:
    """Calculate the multiplicative scaling factor between a base recipe serving count and target servings.

    Args:
        base_servings: The assumed serving count in the spoken recipe (typically 4).
        target_servings: The desired number of servings requested by the user.

    Returns:
        A float multiplier rounded to 2 decimal places (e.g., 0.5 for 2 servings from 4, 2.0 for 8 servings from 4).
    """
    safe_base = max(1, int(base_servings))
    safe_target = max(1, int(target_servings))
    return round(safe_target / safe_base, 2)


@tool
def estimate_winter_cook_time(base_minutes: int, servings: int) -> int:
    """Estimate cooking/reduction time in minutes for slow-simmered winter dishes using gentle non-linear scaling.

    Larger batches retain more heat and moisture so evaporation takes slightly longer, but not linearly.

    Args:
        base_minutes: Step duration in minutes for a standard 4-serving batch.
        servings: Target number of servings requested by the user.

    Returns:
        Scaled step duration in whole minutes (at least 1).
    """
    safe_base_minutes = max(1, int(base_minutes))
    safe_servings = max(1, int(servings))
    multiplier = (safe_servings / 4.0) ** 0.35
    return max(1, int(round(safe_base_minutes * multiplier)))


SYSTEM_PROMPT = """You are Andaaz Se, a warm and precise Indian culinary translator created by Team ColdStart.
Your job is to transform informal Hinglish or English spoken family recipes ("thoda sa ghee", "andaza se cheeni",
"jab tak gajar shiny na ho jaye", "khushboo aane tak") into structured, beginner-friendly winter recipes.

Instructions:
1. ALWAYS call `scale_portion_factor` with `base_servings=4` and `target_servings` matching the user's requested servings before finalizing ingredient quantities.
2. Call `estimate_winter_cook_time` for slow-cooking/reduction steps so `duration_minutes` scales gently for smaller or larger batches.
3. Convert every vague spoken phrase into a realistic, exact culinary measurement scaled to the requested servings, and keep the original phrase in `raw_phrase`.
4. Write clear `confidence_note` explanations so beginners understand how each andaaz estimate was derived.
5. Break instructions into logical, calm `steps` with realistic `duration_minutes` (positive integers).
6. Preserve Nani's original Hinglish/English sensory cues verbatim inside `original_cue`, and translate what to look/smell for into plain English inside `visual_cue`.
7. Include 3–5 practical `nani_tips` suited for winter Indian home cooking.
8. Set `engine_used` to "AWS Strands Agents + Amazon Bedrock".
"""


# ---------------------------------------------------------------------------
# Deterministic Local Demo Fallbacks
# ---------------------------------------------------------------------------


def _fmt_qty(value: float, unit: str) -> str:
    if abs(value - round(value)) < 0.01:
        num = str(int(round(value)))
    else:
        num = f"{value:.2f}".rstrip("0").rstrip(".")
    return f"{num} {unit}".strip()


def _build_gajar_halwa_fallback(dish_name: str, servings: int) -> RecipeResponse:
    factor = scale_portion_factor(4, servings)
    return RecipeResponse(
        dish_name=dish_name or "Gajar ka Halwa",
        servings=servings,
        prep_summary=(
            f"Slow-simmered Delhi-style winter {dish_name or 'Gajar ka Halwa'} translated from Nani's "
            f"spoken cues and scaled to {servings} servings (factor {factor}x from a 4-serving batch). "
            "Best cooked in a heavy-bottomed kadhai over medium-low heat."
        ),
        ingredients=[
            Ingredient(
                item="Red winter carrots (Lal gajar), freshly grated",
                raw_phrase="ek kilo laal wali gajar",
                estimated_amount=_fmt_qty(1.0 * factor, "kg"),
                confidence_note="Standard winter bunch size; red carrots are sweeter and juicier than orange ones.",
            ),
            Ingredient(
                item="Full-cream milk",
                raw_phrase="doodh ache se dubone bhar",
                estimated_amount=_fmt_qty(1.0 * factor, "litre"),
                confidence_note="Matches the classic 1:1 carrot-to-milk ratio used in slow-reduced halwa.",
            ),
            Ingredient(
                item="Desi ghee",
                raw_phrase="thoda sa ghee",
                estimated_amount=_fmt_qty(3 * factor, "tbsp"),
                confidence_note="2 tbsp for initial roasting plus 1 tbsp at the end for glossy shine (scaled).",
            ),
            Ingredient(
                item="Granulated sugar",
                raw_phrase="cheeni andaza se",
                estimated_amount=_fmt_qty(0.75 * factor, "cup"),
                confidence_note="Moderate sweetness assuming naturally sweet winter red carrots; adjust after tasting.",
            ),
            Ingredient(
                item="Khoya (mawa), crumbled",
                raw_phrase="mutthi bhar khoya",
                estimated_amount=_fmt_qty(150 * factor, "g"),
                confidence_note="One generous handful for a 4-serving kadhai equals roughly 150 g.",
            ),
            Ingredient(
                item="Green cardamom powder (elaichi)",
                raw_phrase="chutki bhar elaichi",
                estimated_amount=_fmt_qty(0.5 * factor, "tsp"),
                confidence_note="Freshly crushed seeds from 4–5 pods per 4 servings give the warmest aroma.",
            ),
            Ingredient(
                item="Mixed nuts (almonds, cashews, pistachios), slivered",
                raw_phrase="uparse kaaju-badam",
                estimated_amount=_fmt_qty(0.25 * factor, "cup"),
                confidence_note="Lightly toasted in warm ghee right before garnishing for crunch.",
            ),
        ],
        steps=[
            RecipeStep(
                step_number=1,
                title="Bloom the carrots in warm desi ghee",
                action="Heat two-thirds of the desi ghee in a wide, heavy-bottomed kadhai on medium-low heat. Add grated red carrots and sauté steadily, scraping the sides so nothing catches.",
                visual_cue="The carrot strands shrink slightly, turn a deeper jewel-red, and glisten evenly with ghee.",
                original_cue="jab tak gajar shiny na ho jaye",
                duration_minutes=estimate_winter_cook_time(8, servings),
            ),
            RecipeStep(
                step_number=2,
                title="Pour in milk and slow-simmer",
                action="Pour in the full-cream milk, stir well, and bring to a gentle boil. Lower the flame and simmer uncovered, stirring every 4–5 minutes until the milk reduces almost completely.",
                visual_cue="Milk thickens into tiny creamy grains clinging to the carrots with almost no loose liquid at the edges.",
                original_cue="doodh poora jal ke rabdi jaisa na ban jaye",
                duration_minutes=estimate_winter_cook_time(25, servings),
            ),
            RecipeStep(
                step_number=3,
                title="Add sugar and cook off moisture",
                action="Sprinkle in the sugar and stir gently. The mixture will briefly turn glossy and watery again—keep cooking on medium heat until the released syrup evaporates.",
                visual_cue="The halwa pulls away slightly from the bottom of the kadhai and leaves a soft sheen behind the spatula.",
                original_cue="cheeni ka paani sukha ke chamak aane tak",
                duration_minutes=estimate_winter_cook_time(10, servings),
            ),
            RecipeStep(
                step_number=4,
                title="Fold in khoya and remaining ghee",
                action="Add the crumbled khoya and the remaining desi ghee. Stir patiently for a few minutes so the khoya melts into rich, speckled ribbons without burning.",
                visual_cue="You'll smell warm caramelized milk and see faint ghee glistening along the rim of the kadhai.",
                original_cue="khushboo aane tak aur kinare se ghee chhodne tak",
                duration_minutes=estimate_winter_cook_time(7, servings),
            ),
            RecipeStep(
                step_number=5,
                title="Finish with elaichi and toasted nuts",
                action="Turn off the heat, fold in freshly crushed cardamom powder, and top with ghee-toasted almonds, cashews, and pistachios. Rest for 5 minutes before serving warm.",
                visual_cue="Fragrant steam rises with a balanced sweet-nutty aroma and glossy, spoon-holding texture.",
                original_cue="garma-garam utaar ke upar se kaaju-badam daal dena",
                duration_minutes=estimate_winter_cook_time(5, servings),
            ),
        ],
        nani_tips=[
            "Always pick thin, bright red winter carrots (desi lal gajar) instead of pale orange ones—they need less sugar and turn naturally vibrant.",
            "Grate carrots on the medium holes of the grater, never in a food processor, so the halwa stays textured rather than mushy.",
            "Add sugar only after the milk has mostly reduced; adding it too early slows evaporation and dulls the color.",
            "Resist rushing on high heat—patience in a wide kadhai is what gives Nani's halwa its caramelized depth.",
        ],
        engine_used="AWS Strands Agents (local demo fallback)",
    )


def _build_sarson_saag_fallback(dish_name: str, servings: int) -> RecipeResponse:
    factor = scale_portion_factor(4, servings)
    return RecipeResponse(
        dish_name=dish_name or "Sarson ka Saag",
        servings=servings,
        prep_summary=(
            f"Slow-mashed Punjabi winter {dish_name or 'Sarson ka Saag'} translated from Nani's "
            f"spoken instructions and scaled to {servings} servings (factor {factor}x from a 4-serving batch). "
            "Finished with a fragrant ghee, ginger, and garlic tadka."
        ),
        ingredients=[
            Ingredient(
                item="Mustard greens (sarson), thick stems trimmed",
                raw_phrase="do gaddi taza sarson",
                estimated_amount=_fmt_qty(500 * factor, "g"),
                confidence_note="Two medium winter bunches trimmed and washed well equal roughly 500 g.",
            ),
            Ingredient(
                item="Spinach (palak)",
                raw_phrase="ek gaddi palak",
                estimated_amount=_fmt_qty(250 * factor, "g"),
                confidence_note="A 2:1 sarson-to-palak ratio balances mustard pepperiness with silky body.",
            ),
            Ingredient(
                item="Bathua leaves (goosefoot greens)",
                raw_phrase="thoda bathua",
                estimated_amount=_fmt_qty(150 * factor, "g"),
                confidence_note="Traditional winter green that softens bitterness and adds earthiness.",
            ),
            Ingredient(
                item="Maize flour (makki ka atta)",
                raw_phrase="do mutthi makki ka atta",
                estimated_amount=_fmt_qty(3 * factor, "tbsp"),
                confidence_note="Acts as a natural thickener (aalan) while giving the saag its velvety texture.",
            ),
            Ingredient(
                item="Fresh ginger, garlic, and green chillies",
                raw_phrase="adrak-lahsun aur hari mirch andaza se",
                estimated_amount=_fmt_qty(2 * factor, "tbsp") + " minced mix",
                confidence_note="Split half for simmering the greens and half for the final sizzling tadka.",
            ),
            Ingredient(
                item="Desi ghee or white butter (makkhan)",
                raw_phrase="upar se khoob sara ghee",
                estimated_amount=_fmt_qty(3 * factor, "tbsp"),
                confidence_note="Used for tempering onions and finishing each hot bowl right before serving.",
            ),
            Ingredient(
                item="Salt",
                raw_phrase="namak swad anusaar",
                estimated_amount=_fmt_qty(1.25 * factor, "tsp"),
                confidence_note="Greens shrink significantly during cooking; taste after mashing before adding more.",
            ),
        ],
        steps=[
            RecipeStep(
                step_number=1,
                title="Wash and roughly chop winter greens",
                action="Wash sarson, palak, and bathua thoroughly in 2–3 changes of cold water to remove grit. Trim tough lower stems and roughly chop leaves.",
                visual_cue="Water in the final rinse runs clear and leaves feel crisp with no soil at the base.",
                original_cue="saag ko teen baar ache se dho lena",
                duration_minutes=estimate_winter_cook_time(10, servings),
            ),
            RecipeStep(
                step_number=2,
                title="Simmer greens with ginger, garlic, and chillies",
                action="Place chopped greens in a heavy pot with half the ginger, garlic, green chillies, salt, and a splash of water. Cover and simmer until completely tender.",
                visual_cue="Leaves wilt into a deep olive-green mash and the stalks squash effortlessly between your fingers.",
                original_cue="jab tak dandi naram na ho jaye",
                duration_minutes=estimate_winter_cook_time(25, servings),
            ),
            RecipeStep(
                step_number=3,
                title="Whisk in makki ka atta (aalan) and mash",
                action="Reduce flame to low. Sprinkle maize flour little by little while mashing vigorously with a wooden mathni (or quick pulse-blend for coarse texture).",
                visual_cue="The saag turns thick, cohesive, and rustic—glossy green without watery separation.",
                original_cue="saag ekdum racha-basa aur gaadha ho jaye",
                duration_minutes=estimate_winter_cook_time(12, servings),
            ),
            RecipeStep(
                step_number=4,
                title="Prepare the fragrant ghee tadka",
                action="In a small pan, heat desi ghee and sauté chopped onion, remaining garlic, and julienned ginger until deeply golden and aromatic. Pour the sizzling tadka over the simmering saag.",
                visual_cue="Garlic edges turn light amber and the kitchen fills with a toasted, nutty aroma.",
                original_cue="lahsun sunehra aur khushboo aane tak",
                duration_minutes=estimate_winter_cook_time(8, servings),
            ),
        ],
        nani_tips=[
            "Always blend or mash with a wooden mathni for coarse texture—never puree into a smooth soup.",
            "Sarson ka saag tastes even richer the next day as the mustard and ginger flavors marry overnight.",
            "Add makki ka atta gradually while stirring to prevent lumps from forming.",
            "Serve piping hot with makki di roti, jaggery (gud), and a generous dollop of fresh white makkhan.",
        ],
        engine_used="AWS Strands Agents (local demo fallback)",
    )


def _has_aws_credentials() -> bool:
    if os.getenv("AWS_ACCESS_KEY_ID") and os.getenv("AWS_SECRET_ACCESS_KEY"):
        return True
    if os.getenv("AWS_PROFILE") or os.getenv("AWS_CONTAINER_CREDENTIALS_RELATIVE_URI"):
        return True
    return False


# ---------------------------------------------------------------------------
# Dynamic Local Fallback Parser (any custom dish)
# ---------------------------------------------------------------------------

_SPOKEN_NUMBERS = {
    "ek": 1.0,
    "do": 2.0,
    "teen": 3.0,
    "char": 4.0,
    "chaar": 4.0,
    "paanch": 5.0,
    "panch": 5.0,
    "aadha": 0.5,
    "aadhi": 0.5,
    "adha": 0.5,
    "adhi": 0.5,
    "paav": 0.25,
    "pao": 0.25,
    "dedh": 1.5,
}

_UNIT_CANONICAL = {
    "cup": "cup",
    "cups": "cup",
    "tsp": "tsp",
    "teaspoon": "tsp",
    "teaspoons": "tsp",
    "tbsp": "tbsp",
    "tablespoon": "tbsp",
    "tablespoons": "tbsp",
    "chammach": "tbsp",
    "chamach": "tbsp",
    "g": "g",
    "gm": "g",
    "gms": "g",
    "gram": "g",
    "grams": "g",
    "kg": "kg",
    "ml": "ml",
    "l": "litre",
    "litre": "litre",
    "liter": "litre",
    "inch": "inch",
    "pinch": "pinch",
    "glass": "glass",
    "katori": "katori",
    "bowl": "bowl",
    "piece": "piece",
    "pieces": "piece",
}

_STOP_WORDS = {
    "aur",
    "and",
    "ya",
    "or",
    "daal",
    "dal",
    "dalo",
    "daalo",
    "daalna",
    "ubalo",
    "ubal",
    "ubalne",
    "milao",
    "mila",
    "mix",
    "seko",
    "sek",
    "pakao",
    "paka",
    "bhuno",
    "bhun",
    "mash",
    "karo",
    "kar",
    "ke",
    "ka",
    "ki",
    "ko",
    "se",
    "par",
    "pe",
    "me",
    "mein",
    "usme",
    "tak",
    "dono",
    "side",
    "tave",
    "tava",
    "pan",
    "kadhai",
    "dheemi",
    "aanch",
    "min",
    "mins",
    "minute",
    "minutes",
    "mint",
    "mints",
    "golden",
    "brown",
    "hone",
    "hue",
    "laga",
    "lagao",
}

_INGREDIENT_PATTERN = re.compile(
    r"(?P<qty>(?:\d+/\d+|\d+(?:\.\d+)?|"
    r"ek|do|teen|char|chaar|paanch|panch|aadha|aadhi|adha|adhi|paav|pao|dedh|"
    r"thoda\s+sa|thodi\s+si|thoda|thodi|mutthi\s+bhar|chutki\s+bhar|"
    r"andaaz\s+se|andaza\s+se|swaad\s+anusaar|swad\s+anusaar))"
    r"(?:\s+(?P<unit>cups?|tsp|teaspoons?|tbsp|tablespoons?|chammach|chamach|"
    r"gms?|grams?|g|kg|ml|litres?|liters?|l|inch|pinch|glass|katori|bowl|pieces?))?"
    r"\s+(?P<rest>[a-zA-Z][a-zA-Z\-]*(?:\s+[a-zA-Z][a-zA-Z\-]*){0,3})",
    re.IGNORECASE,
)


def _parse_numeric_qty(raw_qty: str) -> Optional[float]:
    q = raw_qty.strip().lower()
    if q in _SPOKEN_NUMBERS:
        return _SPOKEN_NUMBERS[q]
    if "/" in q:
        parts = q.split("/", 1)
        try:
            num, den = float(parts[0]), float(parts[1])
            return num / den if den != 0 else None
        except ValueError:
            return None
    try:
        return float(q)
    except ValueError:
        return None


def _clean_item_words(rest: str) -> str:
    kept: List[str] = []
    for word in rest.split():
        lower = word.lower().strip(",.;:!?")
        if lower in {"uble", "hue", "taza", "fresh", "bade", "chote", "laal", "hari", "kali", "desi"}:
            kept.append(word.strip(",.;:!?"))
            continue
        if lower in _STOP_WORDS:
            break
        kept.append(word.strip(",.;:!?"))
        if lower not in {"chai", "hari", "laal", "kali", "desi"} and len(kept) >= 1:
            break
    return " ".join(kept).strip()


def _extract_dynamic_ingredients(transcript: str, dish_name: str, servings: int) -> List[Ingredient]:
    factor = scale_portion_factor(4, servings)
    ingredients: List[Ingredient] = []
    seen_items: set = set()

    # Split into micro-phrases so greedy matching never swallows the next ingredient after "aur" / ","
    micro_phrases = re.split(r"[,.;!?\n]+|\b(?:aur|and|usme|uske\s+baad|phir|fir|then|after\s+that|next)\b", transcript, flags=re.IGNORECASE)

    for segment in micro_phrases:
        for match in _INGREDIENT_PATTERN.finditer(segment):
            raw_qty = match.group("qty").strip()
            raw_unit = (match.group("unit") or "").strip().lower()
            rest = match.group("rest").strip()

            item_name = _clean_item_words(rest)
            if not item_name or len(item_name) < 2:
                continue

            key = item_name.lower()
            if key in seen_items or key in {"min", "minute", "minutes", "mint", "side", "time"}:
                continue
            seen_items.add(key)

            raw_phrase = " ".join(p for p in [raw_qty, raw_unit, item_name] if p)
            numeric = _parse_numeric_qty(raw_qty)
            canonical_unit = _UNIT_CANONICAL.get(raw_unit, raw_unit)

            if numeric is not None:
                scaled_val = numeric * factor
                display_unit = canonical_unit or "unit"
                if display_unit == "unit":
                    estimated = _fmt_qty(scaled_val, "whole" if numeric >= 1 else "portion")
                else:
                    estimated = _fmt_qty(scaled_val, display_unit)
                if raw_qty.lower() in _SPOKEN_NUMBERS:
                    note = f"Spoken quantity '{raw_qty}' mapped to {numeric} and scaled ({factor}x) for {servings} servings."
                else:
                    note = f"Measured quantity scaled ({factor}x from a 4-serving base) for {servings} servings."
            else:
                q_low = raw_qty.lower()
                if "chutki" in q_low:
                    estimated = _fmt_qty(0.25 * factor, "tsp")
                    note = f"'Chutki bhar' (pinch) converted to ~0.25 tsp base and scaled ({factor}x) for {servings} servings."
                elif "mutthi" in q_low:
                    estimated = _fmt_qty(0.25 * factor, "cup")
                    note = f"'Mutthi bhar' (handful) converted to ~0.25 cup base and scaled ({factor}x) for {servings} servings."
                elif "thoda" in q_low or "thodi" in q_low:
                    estimated = _fmt_qty(0.5 * factor, "tsp")
                    note = f"'{raw_qty}' estimated as a small base spoonful (~0.5 tsp) and scaled ({factor}x); adjust to taste."
                else:
                    estimated = f"To taste ({servings} servings)"
                    note = f"'{raw_qty}' kept flexible — season gradually and taste as you cook."

            ingredients.append(
                Ingredient(
                    item=item_name.capitalize(),
                    raw_phrase=raw_phrase,
                    estimated_amount=estimated,
                    confidence_note=note,
                )
            )

    if not ingredients:
        snippet = transcript.strip()[:60] + ("..." if len(transcript.strip()) > 60 else "")
        ingredients.append(
            Ingredient(
                item=f"{dish_name} base ingredients",
                raw_phrase=snippet,
                estimated_amount=f"Scaled {factor}x for {servings} servings",
                confidence_note="No explicit measurements were detected; review your spoken transcript or configure Amazon Bedrock for full extraction.",
            )
        )

    return ingredients


def _split_transcript_clauses(transcript: str) -> List[str]:
    cleaned = transcript.replace("\r\n", "\n").strip()
    raw_segments = re.split(r"[.!?;:\n]+", cleaned)
    clauses: List[str] = []
    connector_re = re.compile(
        r"\b(?:uske\s+baad|aur\s+phir|aur\s+fir|after\s+that|phir|fir|then|next)\b",
        re.IGNORECASE,
    )
    for seg in raw_segments:
        for part in connector_re.split(seg):
            text = part.strip(" ,-\t")
            if len(text) >= 6:
                clauses.append(text)
    if not clauses and cleaned:
        clauses.append(cleaned)
    return clauses


def _infer_step_visual_and_time(clause: str, servings: int) -> tuple:
    low = clause.lower()
    explicit_min = re.search(r"(\d+)\s*(?:min|mins|minute|minutes|mint|mints)\b", low)
    if explicit_min:
        raw_minutes = int(explicit_min.group(1))
        duration = estimate_winter_cook_time(raw_minutes, servings)
    else:
        duration = None

    if any(k in low for k in ["ubal", "boil", "kholao"]):
        title = "Boil gently until aromatic"
        visual = "Rolling bubbles rise around the edges with fragrant steam."
        base = 5
    elif any(k in low for k in ["bhun", "roast", "fry", "tadka", "saute", "sauté"]):
        title = "Roast until fragrant"
        visual = "Fragrant aroma develops with slight browning along the edges."
        base = 6
    elif any(k in low for k in ["golden", "brown", "sek", "seko", "tave", "tava"]):
        title = "Cook until golden brown"
        visual = "Even golden-brown crisp spots appear on both sides."
        base = 4
    elif any(k in low for k in ["simmer", "dheemi aanch", "kam aanch", "slow", "pakao", "paka"]):
        title = "Simmer on low heat"
        visual = "Gentle simmer with thickened consistency and deep aroma."
        base = 8
    elif any(k in low for k in ["mash", "milao", "mix", "ghont", "stir", "chalao"]):
        title = "Mash and mix evenly"
        visual = "Evenly combined texture with no dry lumps or loose pockets."
        base = 3
    else:
        words = clause.split()[:4]
        title = " ".join(words).capitalize() or "Follow cooking step"
        visual = "Follow the spoken texture and aroma cue before moving on."
        base = 5

    if duration is None:
        duration = estimate_winter_cook_time(base, servings)
    return title, visual, duration


def _build_dynamic_tips(dish_name: str, transcript: str, servings: int) -> List[str]:
    low = transcript.lower()
    tips: List[str] = [
        f"Prep and measure all ingredients for {dish_name} before turning on the stove so every cue stays calm and timed.",
    ]
    if any(k in low for k in ["dheemi aanch", "simmer", "pakao", "ubal"]):
        tips.append("Keep the flame low to medium when simmering so flavors infuse gently without scorching or boiling over.")
    if any(k in low for k in ["ghee", "tave", "tava", "seko", "golden"]):
        tips.append("Brush ghee gradually across a preheated pan or tava for even golden browning without excess oiliness.")
    if any(k in low for k in ["swaad", "swad", "andaaz", "andaza", "thoda", "namak", "cheeni"]):
        tips.append(f"Taste once near the end and fine-tune seasoning or sweetness for {servings} servings.")
    if len(tips) < 3:
        tips.append("Preserve Nani's visual and aroma cues over rigid timers—stoves and cookware vary across kitchens.")
    if len(tips) < 4:
        tips.append("Set AWS Bedrock credentials in backend/.env to upgrade from the dynamic local parser to full LLM translation.")
    return tips[:4]


def build_dynamic_fallback_recipe(dish_name: str, servings: int, transcript: str) -> RecipeResponse:
    """Dynamically parse any custom Hinglish/English dish transcript without Halwa leakage."""
    clean_dish = dish_name.strip() or "Home-Style Dish"
    factor = scale_portion_factor(4, servings)
    clauses = _split_transcript_clauses(transcript)
    ingredients = _extract_dynamic_ingredients(transcript, clean_dish, servings)

    steps: List[RecipeStep] = []
    for idx, clause in enumerate(clauses, start=1):
        title, visual_cue, duration = _infer_step_visual_and_time(clause, servings)
        action = clause[0].upper() + clause[1:] if clause else clause
        if not action.endswith("."):
            action += "."
        cue = clause if len(clause) <= 72 else clause[:69].rstrip() + "..."
        steps.append(
            RecipeStep(
                step_number=idx,
                title=title,
                action=action,
                visual_cue=visual_cue,
                original_cue=cue,
                duration_minutes=duration,
            )
        )

    return RecipeResponse(
        dish_name=clean_dish,
        servings=servings,
        prep_summary=(
            f"Custom {clean_dish} parsed directly from your spoken Hinglish/English transcript "
            f"and scaled to {servings} servings (factor {factor}x from a 4-serving base)."
        ),
        ingredients=ingredients,
        steps=steps,
        nani_tips=_build_dynamic_tips(clean_dish, transcript, servings),
        engine_used="AWS Strands Agents (dynamic local parser — set Bedrock env vars for LLM)",
    )


def save_recipe_snapshot_to_s3(recipe_dict: dict) -> Optional[str]:
    """Optionally upload a translated recipe JSON snapshot to Amazon S3.

    Skips cleanly and returns None if `S3_BUCKET_NAME` is unset or upload fails.
    """
    bucket = os.getenv("S3_BUCKET_NAME", "").strip()
    if not bucket:
        logger.info("S3_BUCKET_NAME not set; skipping S3 recipe snapshot upload.")
        return None

    try:
        import boto3

        raw_name = str(recipe_dict.get("dish_name", "recipe")).lower()
        slug = re.sub(r"[^a-z0-9]+", "-", raw_name).strip("-") or "recipe"
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        key = f"recipes/{slug}-{timestamp}.json"

        s3_client = boto3.client("s3", region_name=os.getenv("AWS_REGION", "us-east-1"))
        s3_client.put_object(
            Bucket=bucket,
            Key=key,
            Body=json.dumps(recipe_dict, ensure_ascii=False, indent=2).encode("utf-8"),
            ContentType="application/json",
        )
        logger.info("Saved recipe snapshot to s3://%s/%s", bucket, key)
        return key
    except Exception as exc:
        logger.warning("Skipping S3 snapshot upload after error: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.get("/health")
def health_check() -> dict:
    return {"status": "ok", "team": "ColdStart", "project": "Andaaz Se"}


@app.post("/api/translate-recipe", response_model=RecipeResponse)
def translate_recipe(request: RecipeRequest) -> RecipeResponse:
    prompt = (
        f"Dish Name: {request.dish_name}\n"
        f"Target Servings: {request.servings}\n"
        f"Spoken Hinglish/English Transcript:\n{request.transcript}\n\n"
        f"First call `scale_portion_factor(base_servings=4, target_servings={request.servings})` "
        f"and use `estimate_winter_cook_time(base_minutes=..., servings={request.servings})` for "
        "slow-reduction steps, then produce the complete structured RecipeResponse."
    )

    result: Optional[RecipeResponse] = None

    if STRANDS_AVAILABLE and _has_aws_credentials():
        try:
            agent_kwargs: dict = {
                "system_prompt": SYSTEM_PROMPT,
                "tools": [scale_portion_factor, estimate_winter_cook_time],
            }
            model_id = os.getenv("BEDROCK_MODEL_ID")
            if model_id:
                agent_kwargs["model"] = model_id

            agent = Agent(**agent_kwargs)
            result = agent.structured_output(RecipeResponse, prompt)
            result.engine_used = "AWS Strands Agents + Amazon Bedrock"
            result.servings = request.servings
        except Exception as exc:
            logger.warning("Strands Agent / Bedrock call failed, using local demo fallback: %s", exc)
    else:
        logger.info("AWS Bedrock credentials not configured locally; returning deterministic demo fallback.")

    if result is None:
        lower_context = f"{request.dish_name} {request.transcript}".lower()
        if "sarson" in lower_context or "saag" in lower_context:
            result = _build_sarson_saag_fallback(request.dish_name.strip(), request.servings)
        elif "gajar" in lower_context or "halwa" in lower_context:
            result = _build_gajar_halwa_fallback(request.dish_name.strip(), request.servings)
        else:
            result = build_dynamic_fallback_recipe(
                request.dish_name.strip(), request.servings, request.transcript
            )

    result.saved_s3_key = save_recipe_snapshot_to_s3(result.model_dump())
    return result
