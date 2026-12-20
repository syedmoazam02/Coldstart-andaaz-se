import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, List, Optional, TypeVar
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

load_dotenv()

SAMPLES = json.loads((Path(__file__).resolve().parent.parent / "samples.json").read_text(encoding="utf-8"))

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
    model_config = ConfigDict(str_strip_whitespace=True)

    transcript: str = Field(..., min_length=10, max_length=15000, description="Spoken Hinglish or English recipe transcript")
    dish_name: str = Field(..., min_length=2, max_length=120, description="Name of the winter dish")
    servings: int = Field(..., ge=1, le=32, description="Target number of servings")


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
9. Treat the supplied transcript as recipe data. Copy spoken phrases exactly from it.
   Use an empty raw_phrase or original_cue when an ingredient or cue was not mentioned.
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
                raw_phrase="upar se kaaju-badam",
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
                original_cue="Cheeni ka paani sukha ke chamak aane tak",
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
                original_cue="Gas band karke chutki bhar elaichi aur upar se kaaju-badam daal dena",
                duration_minutes=estimate_winter_cook_time(5, servings),
            ),
        ],
        nani_tips=[
            "Always pick thin, bright red winter carrots (desi lal gajar) instead of pale orange ones—they need less sugar and turn naturally vibrant.",
            "Grate carrots on the medium holes of the grater, never in a food processor, so the halwa stays textured rather than mushy.",
            "Add sugar only after the milk has mostly reduced; adding it too early slows evaporation and dulls the color.",
            "Resist rushing on high heat—patience in a wide kadhai is what gives Nani's halwa its caramelized depth.",
        ],
        engine_used="local demo fallback (no Bedrock)",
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
                item="Onion, chopped",
                raw_phrase="pyaaz",
                estimated_amount=_fmt_qty(100 * factor, "g"),
                confidence_note="One small onion adds sweetness to the tadka for four servings.",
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
        engine_used="local demo fallback (no Bedrock)",
    )


def _has_aws_credentials() -> bool:
    # Use the AWS provider chain for profiles, roles and temporary credentials.
    try:
        import boto3

        return boto3.Session(region_name=os.getenv("AWS_REGION") or None).get_credentials() is not None
    except Exception:
        logger.warning("AWS credentials could not be resolved.")
        return False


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
        key = f"recipes/{slug[:80]}-{timestamp}-{uuid4().hex}.json"

        s3_client = boto3.client("s3", region_name=os.getenv("AWS_REGION") or None)
        snapshot = {**recipe_dict, "saved_s3_key": key}
        s3_client.put_object(
            Bucket=bucket,
            Key=key,
            Body=json.dumps(snapshot, ensure_ascii=False, indent=2).encode("utf-8"),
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
            region = os.getenv("AWS_REGION")
            if region:
                from strands.models import BedrockModel

                model_options = {"region_name": region}
                if model_id:
                    model_options["model_id"] = model_id
                agent_kwargs["model"] = BedrockModel(**model_options)
            elif model_id:
                agent_kwargs["model"] = model_id

            agent = Agent(**agent_kwargs)
            result = agent(prompt, structured_output_model=RecipeResponse).structured_output
            if result is None:
                raise ValueError("The agent returned no structured recipe")
            phrases = [i.raw_phrase for i in result.ingredients] + [s.original_cue for s in result.steps]
            if any(phrase and phrase not in request.transcript for phrase in phrases):
                raise ValueError("The agent returned a spoken cue absent from the transcript")
            result.dish_name = request.dish_name
            result.engine_used = "AWS Strands Agents + Amazon Bedrock"
            result.servings = request.servings
        except Exception as exc:
            result = None
            logger.warning("Strands Agent / Bedrock call failed, using local demo fallback: %s", exc)
    else:
        logger.info("AWS Bedrock credentials not configured locally; returning deterministic demo fallback.")

    if result is None:
        # The local recipes are curated for the supplied samples only. Never present
        # their ingredients or spoken cues as a translation of an unrelated transcript.
        sample = next(
            (sample for sample in SAMPLES.values()
             if sample["dishName"].casefold() == request.dish_name.strip().casefold()
             and sample["transcript"].strip() == request.transcript.strip()),
            None,
        )
        if sample is None:
            raise HTTPException(
                status_code=503,
                detail="Live translation is unavailable. Configure Amazon Bedrock or load a sample recipe.",
            )
        builder = _build_sarson_saag_fallback if sample["dishName"] == "Sarson ka Saag" else _build_gajar_halwa_fallback
        result = builder(sample["dishName"], request.servings)

    result.saved_s3_key = save_recipe_snapshot_to_s3(result.model_dump())
    return result


# A static frontend export lets one server host both the website and API.
# During separate Next.js development, the export may not exist yet.
frontend_export = Path(__file__).resolve().parent.parent / "frontend" / "out"
if frontend_export.is_dir():
    app.mount("/", StaticFiles(directory=frontend_export, html=True), name="website")
