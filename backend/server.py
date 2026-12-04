'''from fastapi import FastAPI, APIRouter, HTTPException
from fastapi.responses import JSONResponse
from dotenv import load_dotenv
from numpy import minimum
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from location_data import lookup_city_location
import os
import logging
import json
import re
import uuid
import asyncio
import math
from pathlib import Path
from typing import List, Optional, Dict,Any,Tuple
from datetime import datetime, timezone
from pydantic import BaseModel, Field, ConfigDict, model_validator
import httpx

from rate_data import (
    USA_BASE_CSA, USA_BASE_UTIL,
    COUNTRY_COST_FACTORS, get_country_cost_factors,
    UTILITY_SYSTEM_WEIGHTS, UTILITY_SYSTEMS,
    REGION_MULTIPLIERS, CIVIL_ACTIVITIES,
    LOCATION_FACTOR, COMPLEXITY_FACTORS,
    BENCHMARK_COMPLEXITY_M, BENCHMARK_STRUCTURAL_M, BENCHMARK_CITY,
    INDUSTRY_PRESETS, COMPLIANCE_ADDER_PCT, CONTINGENCY_PCT,
    CURRENCY_SYMBOLS, CITY_FACTORS, city_factor_lookup, get_benchmark_city_factors,
    PRODUCT_CATEGORY_LOAD, FLOOR_LOAD_REL_1500, get_floor_load_multiplier,
    EMPLOYEE_FACILITY_RATES, get_employee_facility_rates,
)

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

app = FastAPI()

origins = [
    "http://localhost:3000",
    "https://constructionestimator.vercel.app",
    "https://constructionestimator-virid.vercel.app",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"^https://constructionestimator-[a-z0-9-]+-divijaakunuri\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
api_router = APIRouter(prefix="/api")
# ---------- Models ----------
class ProjectInputs(BaseModel):
    model_config = ConfigDict(extra="allow")
    # Step 1 - Project Identification
    project_name: str = "Chocolate & Bakery Manufacturing Plant"
    project_type: str = "Greenfield"           # Greenfield / Brownfield / Retrofit
    industry_type: str = "FMCG"                 # Food / FMCG / Warehouse / Process Building
    product_category: str = "Chocolate"   # Chocolate Plant / Biscuit Plant / ...
    location_city: str = "Opava"
    location_country: str = "Czech Republic"
    region: str = "MEU"                      # Stage 2 region                   # Stage 3 world/continent
    location_tier: str = "Metro"                # Metro / Non-Metro / Remote
    # Step 2 - geometry
    building_type: str = "Industrial Building (RCC + PEB)"
    length_m: float = 185.0
    width_m: float = 24.0
    height_m: float = 7
    num_floors: int = 1
    bay_spacing_m: float = 8.0
        # Finished Goods (FG) Warehouse Selection
    
    # Finished Goods Warehouse Selection
    fg_warehouse_type: str = ""

    # Chocolate FG Warehouse Geometry
    fg_wh_chocolate_length_m: Optional[float] = 50.0
    fg_wh_chocolate_width_m: Optional[float] = 24.0
    fg_wh_chocolate_height_m: Optional[float] = 14.0
    fg_wh_chocolate_num_floors: int = 1

    # Bakery FG Warehouse Geometry
    fg_wh_bakery_length_m: Optional[float] = 50.0
    fg_wh_bakery_width_m: Optional[float] = 24.0
    fg_wh_bakery_height_m: Optional[float] = 14.0
    fg_wh_bakery_num_floors: int = 1

    # Raw Material Warehouse
    rm_wh_length_m: Optional[float] = 50.0
    rm_wh_width_m: Optional[float] = 24.0
    rm_wh_height_m: Optional[float] = 14.0
    rm_wh_num_floors: int = 1
    rm_wh_optimize_columns: str = "No"
    rm_wh_bay_spacing_m: Optional[float] = None
    rm_wh_climate_controlled: bool = False

    building_components: List[str] = Field(default_factory=lambda: [
    "Admin Building","RM Warehouse","Production Floor","Utilities Block","Territory Packaging Hall","R&D Center",
    ])
    # Step 3 - structural & site
    
    sbc_soil_type: str = "Soft"           # Bearing capacity type               # Hard / Medium / Soft
    foundation_type: List[str] = Field(default_factory=lambda: ["Isolated Footing"])
    column_type: str = "RCC"
    roof_type: str = "RCC Slab"
    roof_types_by_floor: List[List[str]] = Field(default_factory=lambda: [["RCC Slab"]])
    seismic_zone: str = "Zone 0 (Very Low)"
    wind_zone: str = "Zone 2"
    wind_speed_ms: float = 45.0
    gwt_depth: str = "Medium (3-8 m)"
    # Step 4 - utilities & process
    utility_scope: List[str] = Field(default_factory=lambda: [
        "Boiler House", "Chiller Plant", "HVAC System", "Air Compressors",
        "WTP", "Fire Fighting System", "Electrical Substation",
    ])
    production_capacity_tpd: float = 120.0
    annual_output_mt: float = 36000.0
    # Chocolate-specific
    cooling_tunnel_load_tr: float = 180.0
    
    humidity_controlled_pct: float = 40.0  # Backward compatibility
    humidity_controlled_min_pct: float = 40.0
    humidity_controlled_max_pct: float = 60.0
    chocolate_storage_temp_c: float = 19.0
    process_hot_water_lph: float = 2500.0
    # Biscuit-specific
    oven_capacity_kg_hr: float = 1200.0
    fuel_type: str = "PNG"                      # PNG / LPG / Diesel / Biomass
    baking_line_qty: int = 2
    compressed_air_demand_cfm: float = 1500.0
    dust_collection_required: bool = True
    cooling_conveyor_load: str = "Standard"
    # Step 5 - infra & site
    include_roads: bool = True
    include_landscaping: bool = True
    include_fence: bool = True
    land_area_sqm: float = 8880.0
    ground_coverage_pct: float = 58.0
    far_fsi: float = 1.2
    water_availability: str = "Municipal + Borewell"
    grid_reliability: str = "Good"
    ambient_temp_range: str = "Temperate (5°C - 30°C)"
    relative_humidity_pct: float = 70.0
    # Employee & Staff Facilities
    male_employees: int = 0
    female_employees: int = 0
    num_employees: int = 0
    special_work_clothing: str = "Yes"
    work_shoes_required: str = "Yes" 
    work_shoes_required: str = "Yes"
    
   
    @model_validator(mode="after")
    def calculate_site_areas(self):
        self.far_fsi = 1.2

        land_area = self.land_area_sqm
        is_warehouse = str(self.product_category or "").strip() == "Warehouse"

        
        if is_warehouse:
            warehouse_type = str(self.fg_warehouse_type or "").strip()
            components = self.building_components or []

            minimum_area = 0.0

            # RM Warehouse is included only when selected.
            if "RM Warehouse" in components:
                rm_length = float(self.rm_wh_length_m or 0)
                rm_width = float(self.rm_wh_width_m or 0)
                rm_floors = self.rm_wh_num_floors

                if not math.isfinite(rm_length) or rm_length <= 0:
                    raise ValueError("RM Warehouse Length must be greater than 0.")
                if not math.isfinite(rm_width) or rm_width <= 0:
                    raise ValueError("RM Warehouse Width must be greater than 0.")
                if rm_floors < 1:
                    raise ValueError("RM Warehouse Floors must be at least 1.")

                minimum_area += rm_length * rm_width * rm_floors

            # FG Warehouse is included based on the user's FG Warehouse Type.
            if warehouse_type in ("Chocolate", "Combo"):
                minimum_area += (
                    float(self.fg_wh_chocolate_length_m or 0)
                    * float(self.fg_wh_chocolate_width_m or 0)
                    * max(1, self.fg_wh_chocolate_num_floors)
                )

            if warehouse_type in ("Bakery", "Combo"):
                minimum_area += (
                    float(self.fg_wh_bakery_length_m or 0)
                    * float(self.fg_wh_bakery_width_m or 0)
                    * max(1, self.fg_wh_bakery_num_floors)
                )

            minimum_area *= 2


        else:
            length = self.length_m
            width = self.width_m

            if not math.isfinite(length) or length <= 0:
                raise ValueError("Length must be greater than 0.")

            if not math.isfinite(width) or width <= 0:
                raise ValueError("Width must be greater than 0.")

            minimum_area = (
                length * width * max(1, self.num_floors) * 2
            )

        if not math.isfinite(land_area) or land_area <= 0:
            raise ValueError("Land Area must be greater than 0.")

        if minimum_area > 0 and land_area < minimum_area:
            raise ValueError(
                f"Land Area must be at least {minimum_area:g} m² "
                "(Built-up Area)."
            )

        return self


    @model_validator(mode="after")
    def validate_employee_counts(self):
        if min(
            self.male_employees,
            self.female_employees,
            self.num_employees,
        ) < 0:
            raise ValueError(
                "Employee counts cannot be negative."
            )

        if (
            self.male_employees + self.female_employees
            != self.num_employees
        ):
            raise ValueError(
                "Male Employees + Female Employees must equal "
                "Total Employees."
            )

        return self
    
    
    @model_validator(mode="after")
    def validate_humidity_range(self):
        minimum = float(self.humidity_controlled_min_pct)
        maximum = float(self.humidity_controlled_max_pct)

        if not (40 <= minimum <= 100):
            raise ValueError(
                "Minimum controlled humidity must be between 40 and 100."
            )

        if not (minimum <= maximum <= 100):
            raise ValueError(
                "Maximum controlled humidity must be greater than or equal to "
                "minimum humidity and cannot exceed 100."
            )

        return self

    
    
    @model_validator(mode="before")
    @classmethod
    def validate_fg_warehouse_dimensions(cls, data):
        if not isinstance(data, dict):
            return data

        warehouse_type = str(
            data.get("fg_warehouse_type", "") or ""
        ).strip()

        if warehouse_type not in ("", "Chocolate", "Bakery", "Combo", "None"):
            raise ValueError("Select a valid FG Warehouse Type.")

        warehouse_checks = []

        if warehouse_type in ("Chocolate", "Combo"):
            warehouse_checks.extend([
                ("fg_wh_chocolate_length_m", "Chocolate FG Warehouse Length", 50.0),
                ("fg_wh_chocolate_width_m", "Chocolate FG Warehouse Width", 24.0),
                ("fg_wh_chocolate_height_m", "Chocolate FG Warehouse Height", 14.0),
            ])

        if warehouse_type in ("Bakery", "Combo"):
            warehouse_checks.extend([
                ("fg_wh_bakery_length_m", "Bakery FG Warehouse Length", 50.0),
                ("fg_wh_bakery_width_m", "Bakery FG Warehouse Width", 24.0),
                ("fg_wh_bakery_height_m", "Bakery FG Warehouse Height", 14.0),
            ])

        for field, label, default_value in warehouse_checks:
            value = data.get(field, default_value)

            try:
                numeric_value = float(value)
            except (TypeError, ValueError):
                raise ValueError(f"{label} must be greater than 0.")

            if not math.isfinite(numeric_value) or numeric_value <= 0:
                raise ValueError(f"{label} must be greater than 0.")

        return data

    

class Estimate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    inputs: Dict[str, Any]
    result: Dict[str, Any]
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())



# ---------- Live commodity / material index ----------
_rate_index_cache: Dict[str, Any] = {"ts": 0, "data": None}

async def get_live_rate_index() -> Dict[str, Any]:
    """Fetch live copper price (USD/lb) from api.gold-api.com as a proxy for
    construction material cost index. Copper is a well-established leading
    indicator for steel + electrical + HVAC costs. Free, keyless endpoint.
    Cache 30 min. Fallback to gold, then to baseline."""
    import time
    now = time.time()
    if _rate_index_cache["data"] and now - _rate_index_cache["ts"] < 1800:
        return _rate_index_cache["data"]

    # Baseline copper price (USD/lb, COMEX HG) - anchors the index at 1.00.
    # Updated to the 2026 copper market (~$4.85/lb) from the old $4.50 anchor.
    BASELINE_COPPER_USD_LB = 4.85
    BASELINE_GOLD_USD_OZ   = 3300.0
    data = {"source": "fallback", "commodity": "copper",
            "price": BASELINE_COPPER_USD_LB, "price_unit": "USD/lb",
            "material_index": 1.00, "delta_pct": 0.0,
            "fetched_at": datetime.now(timezone.utc).isoformat()}

    async def _try(url: str, symbol: str, baseline: float, unit: str):
        async with httpx.AsyncClient(timeout=6.0) as c:
            r = await c.get(url)
            if r.status_code != 200:
                return None
            j = r.json()
            price = float(j.get("price") or 0)
            if price <= 0:
                return None
            idx = max(0.80, min(1.35, price / baseline))
            return {
                "source": "api.gold-api.com",
                "commodity": symbol,
                "price": round(price, 4),
                "price_unit": unit,
                "material_index": round(idx, 4),
                "delta_pct": round((idx - 1.0) * 100, 2),
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }

    try:
        d = await _try("https://api.gold-api.com/price/HG", "copper", BASELINE_COPPER_USD_LB, "USD/lb")
        if not d:
            d=None
        if d:
            data = d
    except Exception as e:
        logging.warning(f"Rate-index API failed, using fallback: {e}")

    _rate_index_cache["data"] = data
    _rate_index_cache["ts"] = now
    return data


# ---------- Fine-grained input multipliers ----------
FOUNDATION_M   = {"Isolated Footing": 0.90, "Raft Foundation": 1.00, "Pile Foundation": 1.28, "Engineering Fill": 1.10}
SBC_M          = {"Hard": 1.14,"Soft": 0.92}
GWT_M          = {"Shallow (<3 m)": 1.18, "Medium (3-8 m)": 1.05, "Deep (>8 m)": 1.00}
WIND_ZONE_M    = {"Zone 1 (Low)": 0.96, "Zone 2": 1.00, "Zone 3": 1.05, "Zone 4 (High)": 1.10, "Zone 5 (Cyclonic)": 1.18}
SEISMIC_ZONE_M = {"Zone 0 (Very Low)": 0.97, "Zone I": 1.00, "Zone II": 1.03, "Zone III": 1.06, "Zone IV": 1.10, "Zone V (High)": 1.16}
ROOF_M         = {"PEB + Insulated Panel": 1.00, "RCC Slab": 1.22, "Metal Deck + Insulation": 1.05}
COLUMN_M       = {"RCC": 1.12, "Steel": 1.00, "RCC+Steel": 1.18}
FUEL_M         = {"PNG": 1.00, "LPG": 1.08, "Diesel": 1.15, "Biomass": 0.92, "Electric": 1.28}
GRID_DG_ADD    = {"Excellent": 0.00, "Good": 0.02, "Average": 0.06, "Poor (frequent outages)": 0.12}
WATER_AVAIL_M  = {"Municipal": 0.85, "Municipal + Borewell": 1.00, "Borewell": 1.08, "Tanker": 1.20, "Recycled + Fresh": 1.10, "Limited": 1.25}
AMBIENT_HVAC_M = {"Tropical (25°C - 40°C)": 1.15, "Temperate (5°C - 30°C)": 1.00, "Cold (-10°C - 15°C)": 1.08, "Hot Arid (30°C - 48°C)": 1.20, "Cool Temperate (0°C - 22°C)": 1.05}
BUILDING_TYPE_M= {"RCC Industrial Building": 1.10, "Industrial Building (RCC + PEB)": 1.00, "Warehouse-PEB": 0.82}
PROJECT_TYPE_M = {"Greenfield": 1.00, "Brownfield / Expansion": 0.94}
INDUSTRY_TYPE_M= { "FMCG": 0.92}
CONVEYOR_M     = {"Light": 0.94, "Standard": 1.00, "Heavy Duty": 1.15}

# ---------- Employee & Staff Facilities ----------
# ---------- Employee & Staff Facilities ----------
# ---------- Employee & Staff Facilities ----------

def calculate_employee_facilities(inp: ProjectInputs) -> Dict[str, Any]:
    admin_building_selected = "Admin Building" in (inp.building_components or [])

    male = max(0, int(inp.male_employees or 0)) if admin_building_selected else 0
    female = max(0, int(inp.female_employees or 0)) if admin_building_selected else 0
    employees = male + female

    clothing = str(inp.special_work_clothing or "Yes").strip().lower() == "yes"
    shoes = str(inp.work_shoes_required or "Yes").strip().lower() == "yes"
    canteen= str(inp.canteen_dining_required or "No").strip().lower() == "yes"
    country = str(inp.location_country or "").strip()


    if employees <= 0:
        return {
            "employees": 0, "male": 0, "female": 0, "lockers": 0,
            "changing_area_sqm": 0, "locker_area_sqm": 0,
            "shoe_storage_area_sqm": 0, "total_area_sqm": 0,
            "seating": 0, "street_shoe_storage_positions": 0,
            "work_shoe_storage_positions": 0, "items": [],
            "estimated_cost": 0, "cost_breakdown": {},
            "design_basis": ("Admin Building not selected"
                             if not admin_building_selected
                             else "No employees entered"
                             ),
            "facility_scope_status": (
                "Employee facilities excluded because Admin Building is not selected"
                if not admin_building_selected
                else "No employee facility scope generated"
                ),
            "locker_dimension_m": {"width": 0.30, "depth": 0.50},
            "locker_dimension_basis": "Germany ASR A4.1 reference module; verify local requirement",
            "shoe_storage_dimension_m": None, "shoe_storage_modules": 0,
            "shoe_storage_basis": "Not required", "changing_room_zones": 0,
            "changing_room_doors": 0, "privacy_partitions": 0,
            "facility_scope_status": "No employee facility scope generated",
            "wet_area_scope": "Not automatically assumed; no shower/wet-area input is provided",
            "fire_safety_scope": "Not applicable",
            "hvac_scope": "Not applicable",
        }

    lockers = employees * 2

    # Individual locker module. Germany ASR A4.1 provides a 0.30 m x 0.50 m
    # reference locker footprint; other countries are treated as planning basis
    # unless a verified local dimensional requirement is available.
    locker_width_m = 0.30
    locker_depth_m = 0.50
    locker_area = lockers * locker_width_m * locker_depth_m
    locker_dimension_basis = (
        "Germany ASR A4.1 reference module"
        if country == "Germany"
        else "Planning module; verify local requirement"
    )

    # Changing-room movement area.
    # The rate is deliberately initialized before any country branching so
    # movement_area can never be undefined.
    movement_rate = 0.50
    rule_basis = "0.50 m²/user planning basis"

    if country == "Canada":
        movement_rate = 0.40
        rule_basis = "Canada regulatory benchmark: 0.40 m²/user"
    elif country == "Germany":
        movement_rate = 0.50
        rule_basis = "Germany ASR A4.1: 0.50 m²/user"

    movement_area = employees * movement_rate if clothing else 0.0
    changing_area = movement_area

    # Seating is required only when a dedicated changing room is provided.
    seating = math.ceil(employees / 4) if clothing else 0

    # Separate storage positions for street shoes and work shoes/boots.
    shoe_width_m = 0.30 if shoes else 0.0
    shoe_depth_m = 0.35 if shoes else 0.0
    shoe_storage_modules = 2 if shoes else 0
    shoe_storage_area = (
        employees * shoe_width_m * shoe_depth_m * shoe_storage_modules
    )
    shoe_storage_basis = (
        "Planning module; verify local requirement" if shoes else "Not required"
    )

    street_shoe_positions = employees if shoes else 0
    work_shoe_positions = employees if shoes else 0

    # The total facility area represents clear changing movement plus
    # locker and shoe-storage footprints. It does NOT enlarge the plant
    # footprint automatically; the facilities are located within the
    # Admin Building.
    total_area = changing_area + locker_area + shoe_storage_area

    # Country-specific employee-facility rates from rate_data.py.
    # These rates are now the explicit cost basis for the employee-facility scope.
    rates = get_employee_facility_rates(country)
    cost_civil_finish = round(total_area * rates["civil_finish"], 2)
    cost_mep = round(total_area * rates["mep"], 2)
    cost_lockers = round(lockers * rates["locker"], 2)
    cost_shoe_storage = round((street_shoe_positions + work_shoe_positions) * rates["shoe_rack"], 2) if shoes else 0
    cost_benches = round(seating * rates["bench"], 2)
    estimated_cost = round(cost_civil_finish + cost_mep + cost_lockers + cost_shoe_storage + cost_benches, 2)
    cost_breakdown = {
        "civil_finish": cost_civil_finish, "mep_fitout": cost_mep,
        "locker_procurement": cost_lockers, "shoe_storage": cost_shoe_storage,
        "benches_seating": cost_benches, "total": estimated_cost,
        "rates_country": country,
        "rate_per_sqm_facility": round(estimated_cost / total_area, 2) if total_area > 0 else 0,
    }

    items = [
        {"item": "Individual Employee Lockers", "quantity": lockers, "unit": "No."},
        {"item": "Male Employee Lockers", "quantity": male, "unit": "No."},
        {"item": "Female Employee Lockers", "quantity": female, "unit": "No."},
        {"item": "Locker Storage Area", "quantity": round(locker_area, 2), "unit": "m²"},
        {"item": "Employee Facility Floor Finish", "quantity": round(total_area, 2), "unit": "m²"},
        {"item": "Employee Facility Ceiling Finish", "quantity": round(total_area, 2), "unit": "m²"},
        {"item": "Employee Facility Lighting", "quantity": round(total_area, 2), "unit": "m² planning area"},
        {"item": "Employee Facility Electrical", "quantity": round(total_area, 2), "unit": "m² planning area"},
    ]

    if shoes:
        items.extend([
            {"item": "Outside / Street Shoe Storage", "quantity": street_shoe_positions, "unit": "Employee positions"},
            {"item": "Non-Marking Work Shoe / Boot Storage", "quantity": work_shoe_positions, "unit": "Employee positions"},
            {"item": "Shoe Storage Planning Area", "quantity": round(shoe_storage_area, 2), "unit": "m²"},
        ])

    if clothing:
        male_room = 1 if male > 0 else 0
        female_room = 1 if female > 0 else 0
        changing_rooms = male_room + female_room
        doors = changing_rooms
        privacy_partitions = max(0, changing_rooms - 1)

        items.extend([
            {"item": "Changing Room Zones", "quantity": changing_rooms, "unit": "No."},
            {"item": "Changing Room Doors", "quantity": doors, "unit": "No."},
        ])

        if privacy_partitions:
            items.append({
                "item": "Privacy / Gender Separation Partition",
                "quantity": privacy_partitions,
                "unit": "No."
            })

        items.extend([
            {"item": "Mechanical / Natural Ventilation Scope", "quantity": round(total_area, 2), "unit": "m² served area"},
            {"item": "Emergency / General Lighting Scope", "quantity": round(total_area, 2), "unit": "m² served area"},
            {"item": "Electrical Power / Small-Power Scope", "quantity": round(total_area, 2), "unit": "m² served area"},
            {"item": "Fire & Life Safety Coordination", "quantity": 1, "unit": "LS"},
            {"item": "Emergency Egress / Access Coordination", "quantity": 1, "unit": "LS"},
            {"item": "Room Construction / Finishes Coordination", "quantity": 1, "unit": "LS"},
        ])

    return {
        "employees": employees,
        "male": male,
        "female": female,
        "lockers": lockers,
        "changing_area_sqm": round(changing_area, 2),
        "locker_area_sqm": round(locker_area, 2),
        "shoe_storage_area_sqm": round(shoe_storage_area, 2),
        "total_area_sqm": round(total_area, 2),
        "seating": seating,
        "street_shoe_storage_positions": street_shoe_positions,
        "work_shoe_storage_positions": work_shoe_positions,
        "estimated_cost": estimated_cost,
        "cost_breakdown": cost_breakdown,
        "locker_sections": 2 if clothing else 1,
        "locker_dimension_m": {
            "width": locker_width_m,
            "depth": locker_depth_m,
        },
        "locker_dimension_basis": locker_dimension_basis,
        "shoe_storage_dimension_m": (
            {"width": shoe_width_m, "depth": shoe_depth_m} if shoes else None
        ),
        "shoe_storage_modules": shoe_storage_modules,
        "shoe_storage_basis": shoe_storage_basis,
        "changing_room_zones": (
            (1 if male > 0 else 0) + (1 if female > 0 else 0)
            if clothing else 0
        ),
        "changing_room_doors": (
            (1 if male > 0 else 0) + (1 if female > 0 else 0)
            if clothing else 0
        ),
        "privacy_partitions": (
            max(
                0,
                ((1 if male > 0 else 0) + (1 if female > 0 else 0)) - 1
            )
            if clothing else 0
        ),
        "facility_location": "Admin Building",
        "design_basis": rule_basis,
        "facility_scope_status": (
            "Calculated planning scope; statutory requirements and detailed engineering govern final design"
        ),
        "wet_area_scope": (
            "Not automatically assumed; no shower/wet-area input is provided"
        ),
        "fire_safety_scope": (
            "Included as coordination scope; final equipment quantities require building/fire-code design"
        ),
        "hvac_scope": (
            "Area served reported; equipment capacity requires engineering design inputs"
        ),
        "items": items,
    }

# ---------- Canonical utility scope mapping ----------
# UI labels are mapped to the actual utility-system basket used for costing.
UTILITY_SCOPE_MAP = {
    "Boiler House": "Steam & Boiler System",
    "Steam Distribution": "Steam & Boiler System",
    "Chiller Plant": "Refrigeration / Cold Chain",
    "HVAC System": "HVAC",
    "Air Compressors": "Compressed Air System",
    "Process Piping": "Utility Piping",
    "WTP": "Water Supply System",
    "Water Treatment Plant": "Water Supply System",
    "Fire Fighting System": "Fire Fighting System",
    "Electrical Substation": "Electrical Infrastructure",
    "DG Backup": "Electrical Infrastructure",
    "Solar Plant": "Electrical Infrastructure",
    "IT/OT System": "IT/OT System",
    "BMS/EMS": "IT/OT System",
    "WMS": "IT/OT System",
    "Warehouse Management System": "IT/OT System",
    "Wastewater Treatment": "Wastewater Treatment",
    "WWTP": "Wastewater Treatment",
    "Steam & Boiler System": "Steam & Boiler System",
    "Refrigeration / Cold Chain": "Refrigeration / Cold Chain",
    "Compressed Air System": "Compressed Air System",
    "Water Supply System": "Water Supply System",
    "Electrical Infrastructure": "Electrical Infrastructure",
    "HVAC": "HVAC",
    "Utility Piping": "Utility Piping",
    "Fire Fighting System": "Fire Fighting System",
    "IT/OT System": "IT/OT System",
    "Wastewater Treatment": "Wastewater Treatment",
}

# ---------- Benchmark basket / scope allocation ----------
# The country factors in rate_data are calibrated at 1500 kg/m².
# The "others_pct" basket contains warehouse/ASRS, EPCM, statutory,
# safety/owner scope and the benchmark contingency. We separate those
# pieces so the user's contingency is applied exactly once.
BENCHMARK_CONTINGENCY_RATE = 0.048
OTHER_SCOPE_WEIGHTS = {
    "Warehouse / ASRS": 0.4045885097,
    "EPCM & Project Management": 0.2879718217,
    "Permits & Insurance / Statutory": 0.0173735066,
    "Safety & Working Dynamics": 0.1856347279,
    "External / Site Development": 0.1044314341,
}

# Product-specific utility intensity is applied to the utility basket,
# not to civil construction. Inputs supplied by the user further refine
# the applicable process systems.
PRODUCT_UTILITY_INTENSITY = {
    "Chocolate": {
        "Refrigeration / Cold Chain": 1.20,
        "HVAC": 1.10,
        "Utility Piping": 1.08,
        "Steam & Boiler System": 1.05,
    },
    "Bakery + Chocolate Combo": {
        "Refrigeration / Cold Chain": 1.18,
        "HVAC": 1.10,
        "Utility Piping": 1.08,
        "Steam & Boiler System": 1.08,
    },
    "Bakery": {
        "Steam & Boiler System": 1.16,
        "Compressed Air System": 1.06,
        "HVAC": 1.08,
        "Refrigeration / Cold Chain": 0.92,
    },
    "Warehouse": {
        "Refrigeration / Cold Chain": 0.70,
        "HVAC": 0.65,
        "Steam & Boiler System": 0.60,
        "Compressed Air System": 0.70,
        "Utility Piping": 0.75,
    },
}

def _safe_factor(value: Any, default: float = 1.0) -> float:
    try:
        x = float(value)
        return x if math.isfinite(x) and x > 0 else default
    except Exception:
        return default

def _market_factor_set(inp: ProjectInputs) -> Dict[str, Any]:
    """Resolve country + city discipline factors without double-counting."""
    country = str(inp.location_country or "").strip()
    region = str(inp.region or "").strip()

    country_data = get_country_cost_factors(country)
    country_known = country in COUNTRY_COST_FACTORS

    # Region is used as the market-family fallback/validation layer.
    region_data = REGION_MULTIPLIERS.get(region, {})
    region_country = region_data.get(country)
    if not country_known and region_country is not None:
        # REGION_MULTIPLIERS may be a legacy scalar or a material/labour dict.
        if isinstance(region_country, dict):
            blended = (
                0.70 * _safe_factor(region_country.get("material"))
                + 0.30 * _safe_factor(region_country.get("labour"))
            )
        else:
            blended = _safe_factor(region_country)
        country_data = {
            "csa_factor": blended,
            "util_factor": blended,
            "others_pct": 0.60,
        }

    requested_city = city_factor_lookup(inp.location_city)
    benchmark_city = get_benchmark_city_factors(country)

    # City data are stored as raw indices. Divide by the country's
    # benchmark-city index so the benchmark city remains exactly 1.00.
    city_rel = {}
    for discipline in ("civil", "mechanical", "electrical", "labour"):
        req = _safe_factor(requested_city.get(discipline))
        bench = _safe_factor(benchmark_city.get(discipline))
        city_rel[discipline] = req / bench if bench else 1.0

    # Blend city material + labour separately by discipline.
    civil_city = 0.70 * city_rel["civil"] + 0.30 * city_rel["labour"]
    mech_city = 0.70 * city_rel["mechanical"] + 0.30 * city_rel["labour"]
    elec_city = 0.70 * city_rel["electrical"] + 0.30 * city_rel["labour"]

    return {
        "country": country,
        "region": region,
        "country_data": country_data,
        "country_known": country_known,
        "city_requested": requested_city,
        "city_benchmark": benchmark_city,
        "city_relative": city_rel,
        "civil_city": civil_city,
        "mechanical_city": mech_city,
        "electrical_city": elec_city,
    }

def _relative_structural_factor(inp: ProjectInputs) -> float:
    """Apply structural inputs as a ratio to the estimator's reference case."""
    def raw_factor(
        foundation_type, sbc, gwt, wind, seismic, column, roof_type, building_type,
        bay_spacing, wind_speed, far_fsi, num_floors, roof_types_by_floor
    ):
        foundation = FOUNDATION_M.get(foundation_type, 1.0)
        raw = (
            foundation
            * SBC_M.get(sbc, 1.0)
            * GWT_M.get(gwt, 1.0)
            * WIND_ZONE_M.get(wind, 1.0)
            * SEISMIC_ZONE_M.get(seismic, 1.0)
            * COLUMN_M.get(column, 1.0)
        )
        roof_m = ROOF_M.get(roof_type, 1.0)
        if roof_types_by_floor:
            vals = []
            for floor in range(max(1, num_floors)):
                roofs = roof_types_by_floor[floor] if floor < len(roof_types_by_floor) else [roof_type]
                roofs = roofs or [roof_type]
                vals.append(sum(ROOF_M.get(r, 1.0) for r in roofs) / len(roofs))
            roof_m = sum(vals) / len(vals)
        raw *= roof_m * BUILDING_TYPE_M.get(building_type, 1.0)
        raw *= (8.0 / max(2.0, bay_spacing)) ** 0.15
        raw *= 1.0 + max(0.0, (wind_speed - 24.0) * 0.008)
        raw *= 1.0 + max(0.0, (far_fsi - 1.5) * 0.06)
        return raw ** (1.0 / 2.5)

    requested = raw_factor(
        inp.foundation_type[0] if inp.foundation_type else "Isolated Footing",
        inp.sbc_soil_type, inp.gwt_depth, inp.wind_zone, inp.seismic_zone,
        inp.column_type, inp.roof_type, inp.building_type, inp.bay_spacing_m,
        inp.wind_speed_ms, inp.far_fsi, inp.num_floors, inp.roof_types_by_floor,
    )
    reference = raw_factor(
        "Isolated Footing", "Soft", "Medium (3-8 m)", "Zone 2",
        "Zone 0 (Very Low)", "Steel", "PEB + Insulated Panel",
        "Industrial Building (RCC + PEB)", 8.0, 24.0, 1.2, 1,
        [["PEB + Insulated Panel"]],
    )
    return max(0.50, min(1.80, requested / reference if reference else 1.0))

def _relative_complexity_factor(inp: ProjectInputs) -> Tuple[float, List[str]]:
    raw = 1.0
    active = []
    for key, enabled in (inp.complexity or {}).items():
        if enabled and key in COMPLEXITY_FACTORS:
            raw *= COMPLEXITY_FACTORS[key]
            active.append(key)
    # The benchmark includes GMP + N+1, so only the delta from that
    # benchmark is applied to avoid compounding the same conditions twice.
    rel = raw / BENCHMARK_COMPLEXITY_M
    return max(0.60, min(1.80, rel)), active

def _product_utility_multiplier(
    inp: ProjectInputs,
    system_name: str,
    humidity_pct: Optional[float] = None,
) -> float:
    
    
    product = str(inp.product_category or "")
    base = PRODUCT_UTILITY_INTENSITY.get(product, {}).get(system_name, 1.0)

    if humidity_pct is None:
        humidity_pct = inp.humidity_controlled_pct

    # Preserve the existing process sizing inputs.
    if "chocolate" in product.lower() or "combo" in product.lower():
        if system_name == "Refrigeration / Cold Chain":
            base *= 1.0 + max(0.0, inp.cooling_tunnel_load_tr - 180.0) / 1800.0
        elif system_name == "HVAC":
            base *= 1.0 + max(0.0, humidity_pct - 40.0) / 1000.0
        elif system_name == "Steam & Boiler System":
            base *= 1.0 + max(0.0, inp.process_hot_water_lph - 2500.0) / 50000.0

    if any(t in product.lower() for t in ("biscuit", "bakery", "wafer", "cookie")):
        if system_name == "Steam & Boiler System":
            base *= 1.0 + max(0.0, inp.oven_capacity_kg_hr - 1200.0) / 20000.0
        elif system_name == "Compressed Air System":
            base *= 1.0 + max(0.0, inp.compressed_air_demand_cfm - 1500.0) / 15000.0

    return max(0.50, min(2.50, base))

def _system_scope_enabled(inp: ProjectInputs, canonical_name: str) -> bool:
    selected = {
        UTILITY_SCOPE_MAP[label]
        for label in (inp.utility_scope or [])
        if label in UTILITY_SCOPE_MAP
    }

    return canonical_name in selected

def compute_estimate(inp: ProjectInputs, live_index: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:

    employee_facilities = calculate_employee_facilities(inp)

    components = inp.building_components or []

    # --------------------------------------------------
    # WAREHOUSE AREA CALCULATIONS
    # --------------------------------------------------

    # RM Warehouse: include only when selected.
    rm_warehouse_area = 0.0

    if "RM Warehouse" in components:
        rm_warehouse_area = (
            float(inp.rm_wh_length_m or 0)
            * float(inp.rm_wh_width_m or 0)
            * max(1, inp.rm_wh_num_floors)
        )

    # FG Warehouse: controlled by FG Warehouse Type.
    fg_type = str(inp.fg_warehouse_type or "").strip()

    chocolate_area = 0.0
    bakery_area = 0.0

    if fg_type in ("Chocolate", "Combo"):
        chocolate_area = (
            float(inp.fg_wh_chocolate_length_m or 0)
            * float(inp.fg_wh_chocolate_width_m or 0)
            * max(1, inp.fg_wh_chocolate_num_floors)
        )

    if fg_type in ("Bakery", "Combo"):
        bakery_area = (
            float(inp.fg_wh_bakery_length_m or 0)
            * float(inp.fg_wh_bakery_width_m or 0)
            * max(1, inp.fg_wh_bakery_num_floors)
        )

    if str(inp.product_category or "").strip() == "Warehouse":
        built_up = (
            rm_warehouse_area
            + chocolate_area
            + bakery_area
        )
    else:
        built_up = (
            inp.length_m
            * inp.width_m
            * max(1, inp.num_floors)
        )

    # --------------------------------------------------
    # MARKET AND ENGINEERING FACTORS
    # --------------------------------------------------

    market = _market_factor_set(inp)
    country_data = market["country_data"]

    floor_load_info = get_floor_load_multiplier(
        product_category=inp.product_category,
        country=inp.location_country,
    )

    floor_load_m = _safe_factor(
        floor_load_info.get("multiplier")
    )

    tier_m = _safe_factor(
        LOCATION_FACTOR.get(inp.location_tier, 1.0)
    )

    structural_rel = _relative_structural_factor(inp)

    complexity_rel, active_complexity = (
        _relative_complexity_factor(inp)
    )

    project_type_rel = (
        1.0
        if inp.project_type == "Greenfield"
        else _safe_factor(
            PROJECT_TYPE_M.get(inp.project_type, 1.0)
        )
    )

    industry_rel = 1.0

    live_m = max(
        0.85,
        min(
            1.15,
            _safe_factor(
                (live_index or {}).get("material_index", 1.0)
            ),
        ),
    )

    # Live commodity index is reporting-only.
    cost_live_m = 1.0

    csa_factor = _safe_factor(
        country_data.get("csa_factor")
    )

    util_factor = _safe_factor(
        country_data.get("util_factor")
    )

    others_pct = max(
        0.0,
        float(country_data.get("others_pct", 0.60)),
    )

    civil_market_m = market["civil_city"]
    mech_market_m = market["mechanical_city"]
    elec_market_m = market["electrical_city"]

    # --------------------------------------------------
    # DIRECT CSA BASKET
    # --------------------------------------------------

    csa_base = USA_BASE_CSA * csa_factor

    csa_m = (
        floor_load_m
        * civil_market_m
        * structural_rel
        * complexity_rel
        * tier_m
        * project_type_rel
        * cost_live_m
    )

    csa_total = round(
        csa_base * built_up * csa_m,
        2,
    )

    civil_weights = {
        "Excavation": 0.055,
        "PCC (M10)": 0.025,
        "RCC Foundation (Raft)": 0.135,
        "Structural Steel (PEB)": 0.245,
        "RCC Superstructure": 0.150,
        "Roofing (Insulated Panel)": 0.075,
        "Flooring (Epoxy + PU)": 0.105,
        "Walls (Block + Plaster + Tile)": 0.115,
        "Plumbing & Sanitary": 0.095,
    }

    civil_scope_names = [
        name
        for name, *_ in CIVIL_ACTIVITIES
        if name in civil_weights
    ]

    weight_sum = (
        sum(civil_weights[n] for n in civil_scope_names)
        or 1.0
    )

    boq_rows: List[Dict[str, Any]] = []
    building_total = 0.0

    # --------------------------------------------------
    # WAREHOUSE CSA COSTS
    # --------------------------------------------------

    fg_warehouse_areas = []

    # RM Warehouse is separately costed for manufacturing projects.
    # Warehouse projects already include its area in built_up.
    if (
        inp.product_category != "Warehouse"
        and rm_warehouse_area > 0
    ):
        fg_warehouse_areas.append(
            ("RM Warehouse", rm_warehouse_area)
        )

    # FG warehouses are controlled by FG Warehouse Type.
    # Warehouse projects already include these areas in built_up.
    if inp.product_category != "Warehouse":

        if chocolate_area > 0:
            fg_warehouse_areas.append(
                ("FG Warehouse - Chocolate", chocolate_area)
            )

        if bakery_area > 0:
            fg_warehouse_areas.append(
                ("FG Warehouse - Bakery", bakery_area)
            )

    fg_warehouse_total = 0.0

    for warehouse_name, warehouse_area in fg_warehouse_areas:

        warehouse_cost = round(
            csa_base * warehouse_area * csa_m,
            2,
        )

        fg_warehouse_total += warehouse_cost

        boq_rows.append({
            "activity": warehouse_name,
            "unit": "m2",
            "quantity": round(warehouse_area, 2),
            "rate": round(
                warehouse_cost / warehouse_area,
                2,
            ),
            "amount": warehouse_cost,
            "category": "Warehouse / CSA",
            "cost_basis": (
                "Country CSA benchmark × warehouse built-up area "
                "× existing city and engineering factors"
            ),
        })

    direct_csa_total = round(
        csa_total + fg_warehouse_total,
        2,
    )

    building_total = round(
        building_total + fg_warehouse_total,
        2,
    )

    for activity, unit, _, category in CIVIL_ACTIVITIES:

        if activity not in civil_weights:
            continue

        amount = round(
            csa_total
            * civil_weights[activity]
            / weight_sum,
            2,
        )

        building_total += amount

        boq_rows.append({
            "activity": activity,
            "unit": unit,
            "quantity": 1,
            "rate": amount,
            "amount": amount,
            "category": category,
            "cost_basis": (
                "Country CSA basket × city × floor-load "
                "× engineering factors"
            ),
        })

    building_total = round(building_total, 2)

    # --------------------------------------------------
    # UTILITY BASKET
    # --------------------------------------------------

    utility_city_weight = (
        0.35 * mech_market_m
        + 0.35 * elec_market_m
        + 0.30 * market["civil_city"]
    )

    grid_reference = (
        1.0 + GRID_DG_ADD.get("Good", 0.0)
    )

    grid_requested = (
        1.0 + GRID_DG_ADD.get(inp.grid_reliability, 0.0)
    )

    utility_environment_m = (
        _safe_factor(
            FUEL_M.get(inp.fuel_type, 1.0)
        )
        * _safe_factor(
            WATER_AVAIL_M.get(
                inp.water_availability,
                1.0,
            )
        )
        * (
            _safe_factor(
                AMBIENT_HVAC_M.get(
                    inp.ambient_temp_range,
                    1.0,
                )
            )
            / _safe_factor(
                AMBIENT_HVAC_M.get(
                    "Temperate (5°C - 30°C)",
                    1.0,
                )
            )
        ) ** 0.35
        * (grid_requested / grid_reference)
    )

    utility_environment_m = max(
        0.65,
        min(1.60, utility_environment_m),
    )

    util_base = USA_BASE_UTIL * util_factor

    utility_rows = []
    utilities_total = 0.0

    product_key = str(inp.product_category or "")

    preset = INDUSTRY_PRESETS.get(
        product_key,
        {"utilities_pct": 0.50},
    )

    product_total_m = max(
        0.35,
        min(
            1.35,
            float(
                preset.get("utilities_pct", 0.50)
            ) / 0.63,
        ),
    )

    selected_systems = {
        name
        for name in UTILITY_SYSTEM_WEIGHTS
        if _system_scope_enabled(inp, name)
    }

    if selected_systems:

        raw_product = {
            name: _product_utility_multiplier(
                inp,
                name,
                humidity_pct=40.0,
            )
            for name in selected_systems
        }

        weighted_raw = sum(
            UTILITY_SYSTEM_WEIGHTS[name][0]
            * raw_product[name]
            for name in selected_systems
        )

        selected_weight = sum(
            UTILITY_SYSTEM_WEIGHTS[name][0]
            for name in selected_systems
        )

        product_normalizer = (
            weighted_raw / selected_weight
            if selected_weight
            else 1.0
        )

        for name, (
            weight,
            discipline,
            description,
        ) in UTILITY_SYSTEM_WEIGHTS.items():

            if name not in selected_systems:
                continue

            discipline_m = {
                "mechanical": mech_market_m,
                "electrical": elec_market_m,
                "civil": market["civil_city"],
            }.get(
                discipline,
                mech_market_m,
            )

            raw_product_m = raw_product[name]

            product_m = (
                raw_product_m / product_normalizer
                if product_normalizer
                else 1.0
            )

            humidity_factor = 1.0

            if name == "HVAC":

                ambient_humidity_factor = (
                    1.0
                    + max(
                        0.0,
                        inp.relative_humidity_pct - 70.0,
                    ) * 0.0025
                )

                minimum_rh = float(
                    inp.humidity_controlled_min_pct
                )

                maximum_rh = float(
                    inp.humidity_controlled_max_pct
                )

                humidity_band = (
                    maximum_rh - minimum_rh
                )

                dehumidification_factor = (
                    max(0.0, maximum_rh - 60.0)
                    * 0.0025
                )

                humidification_factor = (
                    max(0.0, 40.0 - minimum_rh)
                    * 0.0025
                )

                precision_factor = (
                    max(0.0, 20.0 - humidity_band)
                    * 0.005
                )

                controlled_humidity_factor = (
                    1.0
                    + dehumidification_factor
                    + humidification_factor
                    + precision_factor
                )

                humidity_factor = (
                    ambient_humidity_factor
                    * controlled_humidity_factor
                )

            # IMPORTANT:
            # Calculate every selected utility system.
            # Previously this calculation was inside the HVAC condition.
            amount = (
                util_base
                * built_up
                * weight
                * product_total_m
                * discipline_m
                * utility_environment_m
                * product_m
                * humidity_factor
                * tier_m
                * project_type_rel
                * complexity_rel
                * cost_live_m
            )

            amount = round(amount, 2)

            utilities_total += amount

            utility_rows.append({
                "name": name,
                "unit": "LS",
                "amount": amount,
                "discipline": discipline,
                "description": description,
                "country_factor": round(
                    util_factor,
                    4,
                ),
                "city_factor": round(
                    discipline_m,
                    4,
                ),
                "product_factor": round(
                    product_total_m
                    * product_m
                    * humidity_factor,
                    4,
                ),
            })

    utilities_total = round(
        utilities_total,
        2,
    )

    if utilities_total > 0:

        boq_rows.append({
            "activity": "Utilities & Process Systems",
            "unit": "LS",
            "quantity": 1,
            "rate": utilities_total,
            "amount": utilities_total,
            "category": "Utilities",
            "scope": utility_rows,
            "cost_basis": (
                "Country utility basket × discipline city factors "
                "× product/process factors"
            ),
        })

    # --------------------------------------------------
    # NON-DIRECT PROJECT BASKET
    # --------------------------------------------------

    direct_total = (
        direct_csa_total + utilities_total
    )

    benchmark_other_pool = (
        direct_total * others_pct
    )

    precont_other = max(
        0.0,
        (
            benchmark_other_pool
            - BENCHMARK_CONTINGENCY_RATE * direct_total
        )
        / (1.0 + BENCHMARK_CONTINGENCY_RATE),
    )

    components = inp.building_components or []

    components = [
        str(component).strip().lower()
        for component in components
    ]

    warehouse_selected = (
        str(inp.product_category or "").strip().lower()
        == "warehouse"
        or fg_type in ("Chocolate", "Bakery", "Combo")
        or any(
            "warehouse" in component
            or component.startswith("wh-")
            for component in components
        )
    )

    scope_flags = {
        "Warehouse / ASRS": warehouse_selected,

        "External / Site Development": bool(
            inp.include_roads
            or inp.include_landscaping
            or inp.include_fence
        ),

        "EPCM & Project Management": True,
        "Permits & Insurance / Statutory": True,
        "Safety & Working Dynamics": True,
    }

    active_weights = {
        key: weight
        for key, weight in OTHER_SCOPE_WEIGHTS.items()
        if scope_flags.get(key, True)
    }

    weight_total = (
        sum(active_weights.values()) or 1.0
    )

    other_rows = []
    other_total = 0.0

    for name, weight in active_weights.items():

        amount = round(
            precont_other * weight / weight_total,
            2,
        )

        if name == "External / Site Development":

            external_items = []

            if inp.include_roads:
                external_items.append({
                    "activity": "Roads, Pathways & Parking",
                    "unit": "m2",
                    "quantity": max(
                        0.0,
                        float(inp.land_area_sqm) * 0.30,
                    ),
                    "category": "Infra",
                })

            if inp.include_fence:
                external_items.append({
                    "activity": "Compound Wall / Fence",
                    "unit": "m",
                    "quantity": max(
                        0.0,
                        4 * (
                            float(inp.land_area_sqm) ** 0.5
                        ),
                    ),
                    "category": "Infra",
                })

            if inp.include_landscaping:
                external_items.append({
                    "activity": "Landscaping",
                    "unit": "m2",
                    "quantity": max(
                        0.0,
                        float(inp.land_area_sqm) * 0.15,
                    ),
                    "category": "Infra",
                })

            # Calculate after all selected external items are added.
            total_quantity = sum(
                item["quantity"]
                for item in external_items
            )

            for item in external_items:

                share = (
                    item["quantity"] / total_quantity
                    if total_quantity > 0
                    else 0
                )

                item_amount = round(
                    amount * share,
                    2,
                )

                other_rows.append({
                    **item,
                    "quantity": round(
                        item["quantity"],
                        2,
                    ),
                    "rate": (
                        round(
                            item_amount / item["quantity"],
                            2,
                        )
                        if item["quantity"] > 0
                        else 0
                    ),
                    "amount": item_amount,
                    "cost_basis": (
                        "Allocated share of existing external/site "
                        "development estimate; quantity is indicative"
                    ),
                })

            other_total += amount
            continue

        other_total += amount

        other_rows.append({
            "activity": name,
            "unit": "LS",
            "quantity": 1,
            "rate": amount,
            "amount": amount,
            "category": "Project Indirect / Scope",
            "cost_basis": (
                "Allocated share of existing non-direct project "
                "estimate; quantity is indicative"
            ),
        })

    # --------------------------------------------------
    # EMPLOYEE AND STAFF FACILITIES
    # --------------------------------------------------

    employee_facility_cost = round(
        employee_facilities.get(
            "estimated_cost",
            0,
        ),
        2,
    )

    if employee_facility_cost > 0:

        other_rows.append({
            "activity": "Employee & Staff Facilities",
            "unit": "LS",
            "quantity": 1,
            "rate": employee_facility_cost,
            "amount": employee_facility_cost,
            "category": "Employee Facilities",
            "scope": employee_facilities["items"],
            "employees": employee_facilities["employees"],
            "lockers": employee_facilities["lockers"],
            "area_sqm": employee_facilities["total_area_sqm"],
            "cost_status": (
                "Costed from country-specific employee facility rates"
            ),
        })

    for row in other_rows:
        boq_rows.append(row)

    other_total = round(
        other_total,
        2,
    )

    # --------------------------------------------------
    # CONTINGENCY AND FINAL TOTAL
    # --------------------------------------------------

    pre_contingency_subtotal = round(
        building_total
        + utilities_total
        + other_total
        + employee_facility_cost,
        2,
    )

    user_contingency_pct = max(
        0.0,
        float(
            getattr(inp, "contingency_pct", 0.0) or 0.0
        ),
    )

    contingency_pct = (
        user_contingency_pct / 100.0
    )

    contingency = round(
        pre_contingency_subtotal * contingency_pct,
        2,
    )

    total = round(
        pre_contingency_subtotal + contingency,
        2,
    )

    boq_rows.append({
        "activity": "Contingency",
        "unit": "LS",
        "quantity": 1,
        "rate": contingency,
        "amount": contingency,
        "category": "Contingency",
    })

    # --------------------------------------------------
    # EXTERNAL DEVELOPMENT TOTAL
    # --------------------------------------------------

    external_activities = {
        "Roads, Pathways & Parking",
        "Compound Wall / Fence",
        "Landscaping",
    }

    external_total = round(
        sum(
            r["amount"]
            for r in other_rows
            if r["activity"] in external_activities
        ),
        2,
    )

    # --------------------------------------------------
    # CONFIDENCE SCORE
    # --------------------------------------------------

    confidence = 88

    if not market["country_known"]:
        confidence -= 10

    if not market["city_requested"].get(
        "matched",
        False,
    ):
        confidence -= 4

    if inp.project_type != "Greenfield":
        confidence -= 5

    if inp.location_tier == "Remote":
        confidence -= 4

    if (live_index or {}).get("source") == "fallback":
        confidence -= 1

    confidence = max(
        45,
        min(96, confidence),
    )

    conf_label = (
        "High"
        if confidence >= 85
        else "Medium"
        if confidence >= 70
        else "Low"
    )

    def pct(x):
        return (
            round((x / total) * 100, 2)
            if total > 0
            else 0
        )

    def cost_per_sqm(x):
        return (
            round(x / built_up, 2)
            if built_up > 0
            else 0
        )

    # --------------------------------------------------
    # COST BREAKDOWN
    # --------------------------------------------------

    breakdown = [
        {
            "name": "Civil / CSA",
            "value": building_total,
            "cost_per_sqm": cost_per_sqm(building_total),
            "pct": pct(building_total),
        },
        {
            "name": "Utilities & Process",
            "value": utilities_total,
            "cost_per_sqm": cost_per_sqm(utilities_total),
            "pct": pct(utilities_total),
        },
        {
            "name": "External / Site Development",
            "value": external_total,
            "cost_per_sqm": cost_per_sqm(external_total),
            "pct": pct(external_total),
        },
        {
            "name": "EPCM & Project Management",
            "value": round(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "EPCM & Project Management"
                ),
                2,
            ),
            "cost_per_sqm": cost_per_sqm(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "EPCM & Project Management"
                )
            ),
            "pct": pct(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "EPCM & Project Management"
                )
            ),
        },
        {
            "name": "Permits & Insurance / Statutory",
            "value": round(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Permits & Insurance / Statutory"
                ),
                2,
            ),
            "cost_per_sqm": cost_per_sqm(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Permits & Insurance / Statutory"
                )
            ),
            "pct": pct(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Permits & Insurance / Statutory"
                )
            ),
        },
        {
            "name": "Safety & Working Dynamics",
            "value": round(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Safety & Working Dynamics"
                ),
                2,
            ),
            "cost_per_sqm": cost_per_sqm(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Safety & Working Dynamics"
                )
            ),
            "pct": pct(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Safety & Working Dynamics"
                )
            ),
        },
        {
            "name": "Warehouse / ASRS",
            "value": round(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Warehouse / ASRS"
                ),
                2,
            ),
            "cost_per_sqm": cost_per_sqm(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Warehouse / ASRS"
                )
            ),
            "pct": pct(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Warehouse / ASRS"
                )
            ),
        },
        {
            "name": "Employee & Staff Facilities",
            "value": employee_facility_cost,
            "cost_per_sqm": cost_per_sqm(employee_facility_cost),
            "pct": pct(employee_facility_cost),
        },
        {
            "name": "Contingency",
            "value": contingency,
            "cost_per_sqm": cost_per_sqm(contingency),
            "pct": pct(contingency),
        },
    ]

    # --------------------------------------------------
    # BOQ RANKING
    # --------------------------------------------------

    sorted_boq = sorted(
        boq_rows,
        key=lambda r: r["amount"],
        reverse=True,
    )

    top12 = []

    for i, row in enumerate(
        sorted_boq[:12],
        start=1,
    ):
        r2 = dict(row)
        r2["rank"] = i
        r2["pct_of_total"] = (
            round(
                (row["amount"] / total) * 100,
                2,
            )
            if total > 0
            else 0
        )
        top12.append(r2)

    # --------------------------------------------------
    # PROJECT DURATION AND UTILITY DEMAND
    # --------------------------------------------------

    duration = round(
        8 + built_up / 6000 + (0.15 * inp.num_floors),
        1,
    )

    cap = inp.production_capacity_tpd

    is_chocolate = (
        "chocolate" in (inp.product_category or "").lower()
        or "combo" in (inp.product_category or "").lower()
    )

    is_biscuit = any(
        t in (inp.product_category or "").lower()
        for t in [
            "biscuit",
            "bakery",
            "wafer",
            "cookie",
        ]
    )

    utility_demand = {
        "water_kld": round(
            max(20, 0.30 * cap * 10),
            0,
        ),
        "steam_kg_hr": round(
            1800 if is_chocolate
            else 2200 if is_biscuit
            else max(1200, cap * 15),
            0,
        ),
        "chiller_tr": round(
            inp.cooling_tunnel_load_tr,
            0,
        ),
        "power_kva": round(
            max(500, cap * 12),
            0,
        ),
        "compressed_air_cfm": round(
            inp.compressed_air_demand_cfm,
            0,
        ),
        "etp_kld": round(
            max(30, cap * 1.2),
            0,
        ),
        "fire_water_m3": 600,
    }

    # --------------------------------------------------
    # COST TREND
    # --------------------------------------------------

    n = max(
        6,
        min(24, int(round(duration))),
    )

    trend = []

    start = datetime.now(timezone.utc)
    cum = 0.0

    for i in range(n):

        x = (i + 1) / n

        cum_pct = (
            1 / (1 + math.exp(-10 * (x - 0.5)))
        )

        period_amount = round(
            total * cum_pct - cum,
            0,
        )

        cum = total * cum_pct

        month = (
            (start.month - 1 + i) % 12 + 1
        )

        year_off = (
            (start.month - 1 + i) // 12
        )

        label = [
            "Jan", "Feb", "Mar", "Apr",
            "May", "Jun", "Jul", "Aug",
            "Sep", "Oct", "Nov", "Dec",
        ][month - 1]

        trend.append({
            "period": (
                f"{label} '{str(start.year + year_off)[-2:]}"
            ),
            "base": round(
                period_amount * 0.96,
                0,
            ),
            "current": round(
                period_amount,
                0,
            ),
            "benchmark": round(
                period_amount * 1.05,
                0,
            ),
        })

    # --------------------------------------------------
    # MARKET DELTA
    # --------------------------------------------------

    benchmark_direct = (
        USA_BASE_CSA + USA_BASE_UTIL
    )

    market_direct_psm = (
        USA_BASE_CSA * csa_factor
        + USA_BASE_UTIL * util_factor
    )

    market_delta = round(
        (
            market_direct_psm / benchmark_direct - 1.0
        ) * 100.0,
        1,
    )

    # --------------------------------------------------
    # FINAL RESPONSE
    # --------------------------------------------------

    return {
        "employee_facilities": employee_facilities,

        "totals": {
            "total_project_cost": total,
            "cost_per_sqm": (
                round(total / built_up, 2)
                if built_up
                else 0
            ),
            "cost_per_mt": (
                round(total / inp.annual_output_mt, 2)
                if inp.annual_output_mt
                else 0
            ),
            "duration_months": duration,
            "confidence_score": confidence,
            "confidence_label": conf_label,
            "contingency": contingency,
            "contingency_pct": user_contingency_pct,
            "region_benchmark_delta_pct": market_delta,
            "built_up_area_sqm": round(
                built_up,
                2,
            ),
            "employee_facility_area_sqm": round(
                employee_facilities["total_area_sqm"],
                2,
            ),
            "employee_lockers": employee_facilities["lockers"],
            "employee_seating": employee_facilities["seating"],
            "employee_shoe_storage_positions": (
                employee_facilities["street_shoe_storage_positions"]
                + employee_facilities["work_shoe_storage_positions"]
            ),
            "employee_facility_cost": employee_facility_cost,
        },

        "breakdown": breakdown,
        "employee_facilities": employee_facilities,
        "boq": sorted_boq,
        "top_cost_items": top12,
        "utilities": utility_rows,
        "utilities_total": utilities_total,
        "utility_demand": utility_demand,
        "cost_trend": trend,

        "multipliers": {
            "region": 1.0,
            "tier": round(tier_m, 4),
            "complexity": round(complexity_rel, 4),
            "building": round(structural_rel, 4),
            "utility": round(utility_environment_m, 4),
            "project_type": round(project_type_rel, 4),
            "live_material_index": round(live_m, 4),
            "floor_load": round(floor_load_m, 4),
            "floor_load_info": floor_load_info,
            "building_components_scope": 1.0,
            "combined": round(
                floor_load_m
                * structural_rel
                * complexity_rel
                * tier_m
                * project_type_rel,
                4,
            ),
            "roof_types_by_floor": inp.roof_types_by_floor,
        },

        "market_factors": {
            "cost_method": (
                "Country benchmark basket + normalized city "
                "adjustment + product/floor-load scope drivers"
            ),
            "region": market["region"],
            "country": market["country"],
            "country_known": market["country_known"],
            "csa_factor": round(csa_factor, 4),
            "util_factor": round(util_factor, 4),
            "others_pct": round(others_pct, 4),
            "city_requested": market["city_requested"].get(
                "resolved"
            ),
            "city_benchmark": (
                market["city_benchmark"].get("resolved")
                if isinstance(
                    market["city_benchmark"],
                    dict,
                )
                else None
            ),
            "city_relative": {
                k: round(v, 4)
                for k, v in market["city_relative"].items()
            },
            "civil_effective": round(
                civil_market_m,
                4,
            ),
            "mechanical_effective": round(
                mech_market_m,
                4,
            ),
            "electrical_effective": round(
                elec_market_m,
                4,
            ),
        },

        "active_complexity": active_complexity,
        "live_rate_index": live_index or {},
    }
# ---------- AI insights ----------
async def generate_ai_insights(inp: ProjectInputs, result: Dict[str, Any]) -> Dict[str, Any]:
    """Use Claude Sonnet 4.5 to generate Key Assumptions, Risk Drivers, Optimization tips."""
    key = os.environ.get("EMERGENT_LLM_KEY")
    if not key:
        return _fallback_insights(inp, result)
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage

        session_id = f"est-{uuid.uuid4().hex[:12]}"
        system_message = (
            "You are a senior construction cost estimator for food-industry manufacturing plants. "
            "Given project inputs and computed estimate, produce concise, JSON-only response with "
            "keys: assumptions (array of 6 short bullets), risks (array of 5 short bullets), "
            "optimizations (array of 4 short bullets), executive_summary (2-3 sentence string). "
            "Return ONLY valid JSON, no markdown fences."
        )
        chat = LlmChat(api_key=key, session_id=session_id, system_message=system_message).with_model(
            "anthropic", "claude-sonnet-4-5-20250929"
        )
        payload = {
            "project": {
                "name": inp.project_name, "type": inp.project_type, "industry": inp.industry_type,
                "location": f"{inp.location_city}, {inp.location_country}", "region": inp.region,
                "tier": inp.location_tier, "capacity_tpd": inp.production_capacity_tpd,
                "annual_mt": inp.annual_output_mt, "built_up_m2": result["totals"]["built_up_area_sqm"],
                "active_complexity": result.get("active_complexity", []),
            },
            "totals_usd": result["totals"],
            "breakdown": result["breakdown"],
        }
        msg = UserMessage(text=f"Project + estimate:\n{json.dumps(payload, indent=2)}\n\nReturn JSON only.")
        text = await chat.send_message(msg)
        # Extract JSON
        m = re.search(r"{[\s\S]*}", text)
        if m:
            data = json.loads(m.group(0))
            return {
                "assumptions": data.get("assumptions", [])[:8],
                "risks": data.get("risks", [])[:8],
                "optimizations": data.get("optimizations", [])[:6],
                "executive_summary": data.get("executive_summary", ""),
                "source": "ai",
            }
    except Exception as e:
        logging.warning(f"AI insight failed: {e}")
    return _fallback_insights(inp, result)


def _fallback_insights(inp: ProjectInputs, result: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "assumptions": [
            "All dimensions in mm, all costs in USD",
            "Rates are inclusive of basic taxes (excl. VAT)",
            "Design basis as per Eurocodes & local standards",
            "Concept level quantities",
            "No night shift considered",
            "Excludes statutory approvals & financing cost",
        ],
        "risks": [
            "Steel price volatility in Europe",
            "Utility equipment lead time",
            "Environmental compliance escalation",
            "Import duty / logistics impact",
            "Skilled labor availability",
        ],
        "optimizations": [
            "Consider PEB alternative for superstructure to reduce steel tonnage",
            "Bulk-procure utility equipment across chocolate + biscuit lines",
            "Evaluate air-cooled vs water-cooled chiller for lower CapEx",
            "Explore solar rooftop for utility power reduction (5-yr payback)",
        ],
        "executive_summary": (
            f"Concept-stage estimate for a {inp.production_capacity_tpd:.0f} TPD "
            f"{inp.industry_type.lower()} manufacturing facility in "
            f"{inp.location_city}, {inp.location_country}. "
            f"Total project cost is USD "
            f"{result['totals']['total_project_cost']:,.0f} "
            f"with {result['totals']['confidence_label'].lower()} confidence."
        ),
    }


# ---------- Routes ----------
@api_router.get("/")
async def root():
    return {"message": "Estimator API online", "version": "1.0.0"}


@api_router.get("/estimator/reference")
async def reference_data():
    """Return dropdown / static reference data for the wizard - grouped by wizard step."""
    return {
        # ---- Stage-based cost intelligence (framework) ----
        "regions": {region: list(countries.keys()) for region, countries in REGION_MULTIPLIERS.items()},        # Stage 2 - Region
        "tiers": list(LOCATION_FACTOR.keys()),              # Stage 1 - Country tier
        # ---- Step 1: Project Identification ----
        "project_types": ["Greenfield", "Brownfield / Expansion"],
        "industries": ["FMCG"],
        "product_categories": list(INDUSTRY_PRESETS.keys()),
        "product_category_load": PRODUCT_CATEGORY_LOAD,
        # ---- Step 2: Building Geometry ----
        "building_types": [
             "RCC Industrial Building", "Industrial Building (RCC + PEB)",
            "Warehouse-PEB",
        ],
        "building_components": [
            "Admin Building","RM Warehouse","Production Floor","WH-Bakery","WH-Chocolate","Utilities Block","Territory Packaging Hall","R&D Center",
        ],
        # ---- Step 3: Structural & Site ----
        "foundation_types": [
            "Isolated Footing", "Raft Foundation","Pile Foundation",
            "Engineering Fill",
        ],
        "sbc_soil_types": [
            "Hard","Soft",
        ],
        "roof_types": ["PEB + Insulated Panel", "RCC Slab", "Metal Deck + Insulation"],
        "column_types": ["RCC", "Steel", "RCC+Steel"],
        "seismic_zones": [
            "Zone 0 (Very Low)", "Zone I", "Zone II", "Zone III",
            "Zone IV", "Zone V (High)",
        ],
        "wind_zones": [
            "Zone 1 (Low)", "Zone 2", "Zone 3", "Zone 4 (High)", "Zone 5 (Cyclonic)",
        ],
        "gwt_depths": ["Shallow (<3 m)", "Medium (3-8 m)", "Deep (>8 m)"],
        # ---- Step 4: Utilities & Process ----
        "utility_scope": [
            "Boiler House", "Chiller Plant", "HVAC System", "Air Compressors",
            "WTP", "Nitrogen/CO2 Plant", "Fire Fighting System",
            "Electrical Substation", "DG Backup", "Solar Plant",
            "Steam Distribution", "Process Piping", "IT/OT System", "BMS/EMS", "WMS",
             "WWTP",
        ],
        "fuel_types": ["PNG", "LPG", "Diesel", "Biomass", "Electric"],
        "cooling_conveyor_load": ["Light", "Standard", "Heavy Duty"],
        # ---- Step 5: Infra & Site ----
        "water_availability": [
            "Municipal", "Municipal + Borewell", "Borewell", "Tanker",
            "Recycled + Fresh", "Limited",
        ],
        "grid_reliability": ["Excellent", "Good", "Average", "Poor (frequent outages)"],
        "ambient_temp_ranges": [
            "Tropical (25°C - 40°C)", "Temperate (5°C - 30°C)", "Cold (-10°C - 15°C)",
            "Hot Arid (30°C - 48°C)", "Cool Temperate (0°C - 22°C)",
        ],
        # ---- Complexity toggles ----
        "complexity": [
            {"key": "brownfield", "label": "Brownfield Tie-ins"},
            {"key": "explosion_risk", "label": "Explosion Risk / Dust Areas"},
            {"key": "utility_redundancy", "label": "Utility Redundancy (N+1)"},
            {"key": "remote_site", "label": "Remote Site"},
        ],
        "currencies": list(CURRENCY_SYMBOLS.keys()),
        "cities": sorted({k.title() for k in CITY_FACTORS.keys()}),
    }


@api_router.get("/estimator/rate-index")
async def rate_index():
    """Live construction material cost index (copper price proxy)."""
    return await get_live_rate_index()


@api_router.post("/estimator/insights")
async def insights(payload: Dict[str, Any]):
    """Return only AI insights for given inputs + result. Runs in parallel with
    the fast calculate path so KPIs update instantly."""
    inp_data = payload.get("inputs") or {}
    result = payload.get("result") or {}
    inp = ProjectInputs(**inp_data)
    ai = await generate_ai_insights(inp, result)
    return ai


@api_router.post("/estimator/calculate")
async def calculate(inp: ProjectInputs):
    live_index = await get_live_rate_index()
    result = compute_estimate(inp, live_index=live_index)
    ai = await generate_ai_insights(inp, result)
    result["insights"] = ai
    return result


@api_router.post("/estimator/calculate-fast")
async def calculate_fast(inp: ProjectInputs):
    """Fast estimate endpoint for live dashboard calculations."""

    try:
        live_index = await get_live_rate_index()

        result = compute_estimate(
            inp,
            live_index=live_index,
        )

        return result

    except Exception as e:
        import traceback

        print("ERROR IN calculate-fast:")
        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail=f"Estimator calculation failed: {str(e)}",
        )


@api_router.post("/estimator/save")
async def save_estimate(payload: Dict[str, Any]):
    inputs = payload.get("inputs")
    result = payload.get("result")
    if not inputs or not result:
        raise HTTPException(400, "inputs and result required")
    est = Estimate(inputs=inputs, result=result)
    doc = est.model_dump()
    await db.estimates.insert_one(doc)
    return {"id": est.id, "created_at": est.created_at}


@api_router.get("/estimator/list")
async def list_estimates():
    docs = await db.estimates.find({}, {"_id": 0}).sort("created_at", -1).to_list(50)
    return [{"id": d["id"], "created_at": d["created_at"],
             "project_name": d["inputs"].get("project_name", "Unnamed"),
             "total": d["result"]["totals"]["total_project_cost"]} for d in docs]




@api_router.get("/estimator/location-lookup")
async def location_lookup(city: str):
    city = city.strip()

    if not city:
        raise HTTPException(
            status_code=400,
            detail="Please enter a city name."
        )

    try:
        locations = await lookup_city_location(city)

        if not locations:
            raise HTTPException(
                status_code=404,
                detail=f"No matching city found for '{city}'."
            )

        return {"locations": locations}

    except HTTPException:
        raise

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Location search timed out. Please try again."
        )

    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Could not connect to the location service."
        )

    except Exception:
        logging.exception("Location lookup failed")
        raise HTTPException(
            status_code=500,
            detail="Location lookup failed. Please try again."
        )



@api_router.get("/estimator/{est_id}")
async def get_estimate(est_id: str):
    doc = await db.estimates.find_one({"id": est_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "not found")
    return doc


app.include_router(api_router)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()'''

from fastapi import FastAPI, APIRouter, HTTPException
from fastapi.responses import JSONResponse
from dotenv import load_dotenv
from numpy import minimum
from fastapi.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from location_data import lookup_city_location
import os
import logging
import json
import re
import uuid
import asyncio
import hashlib
import math
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from typing import List, Optional, Dict,Any,Tuple
from datetime import datetime, timezone
from pydantic import BaseModel, Field, ConfigDict, model_validator
import httpx

from rate_data import (
    USA_BASE_CSA, USA_BASE_UTIL,
    COUNTRY_COST_FACTORS, get_country_cost_factors,
    UTILITY_SYSTEM_WEIGHTS, UTILITY_SYSTEMS,
    REGION_MULTIPLIERS, CIVIL_ACTIVITIES,
    LOCATION_FACTOR, COMPLEXITY_FACTORS,
    BENCHMARK_COMPLEXITY_M, BENCHMARK_STRUCTURAL_M, BENCHMARK_CITY,
    INDUSTRY_PRESETS, COMPLIANCE_ADDER_PCT, CONTINGENCY_PCT,
    CURRENCY_SYMBOLS, CITY_FACTORS, city_factor_lookup, get_benchmark_city_factors,
    PRODUCT_CATEGORY_LOAD, FLOOR_LOAD_REL_1500, get_floor_load_multiplier,
    EMPLOYEE_FACILITY_RATES, get_employee_facility_rates,
)

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ["MONGO_URL"]

parsed = urlparse(mongo_url)
print("MONGO_RUNTIME_USER:", parsed.username)
print("MONGO_RUNTIME_HOST:", parsed.hostname)
print(
    "MONGO_RUNTIME_AUTH_SOURCE:",
    parse_qs(parsed.query).get("authSource", ["(default)"])[0],
)
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

app = FastAPI()


# ==========================================
# GLOBAL RATE DATABASE INITIALIZATION
# ==========================================

@app.on_event("startup")
async def initialize_rate_database():

    # Standard item catalogue
    await db.rate_catalog.create_index(
        [("item_code", 1)],
        unique=True
    )

    await db.rate_catalog.create_index(
        [("category", 1), ("item_name", 1)]
    )

    # Latest validated rates
    await db.rate_current.create_index(
        [
            ("item_code", 1),
            ("country", 1),
            ("city", 1),
            ("location_tier", 1)
        ],
        unique=True
    )

    await db.rate_current.create_index(
        [("country", 1), ("city", 1), ("category", 1)]
    )

    await db.rate_current.create_index(
        [("last_updated", -1)]
    )

    # Historical price records
    await db.rate_history.create_index(
        [
            ("item_code", 1),
            ("country", 1),
            ("city", 1),
            ("effective_date", -1)
        ]
    )

    # External data sources
    await db.rate_sources.create_index(
        [("source_id", 1)],
        unique=True
    )

    # Automated update logs
    await db.rate_update_logs.create_index(
        [("created_at", -1)]
    )
    
    # ==========================================
    # GLOBAL STANDARD RATE CATALOGUE
    # ==========================================

    global_rate_catalogue = [

        # ---------- MATERIALS ----------
        {
            "item_code": "MAT-CEM-001",
            "category": "materials",
            "item_name": "Ordinary Portland Cement",
            "specification": "OPC 43 Grade",
            "unit": "MT"
        },
        {
            "item_code": "MAT-CEM-002",
            "category": "materials",
            "item_name": "Portland Cement",
            "specification": "OPC 53 Grade",
            "unit": "MT"
        },
        {
            "item_code": "MAT-CON-001",
            "category": "materials",
            "item_name": "Ready Mix Concrete",
            "specification": "M25",
            "unit": "m3"
        },
        {
            "item_code": "MAT-CON-002",
            "category": "materials",
            "item_name": "Ready Mix Concrete",
            "specification": "M30",
            "unit": "m3"
        },
        {
            "item_code": "MAT-STE-001",
            "category": "materials",
            "item_name": "Reinforcement Steel",
            "specification": "Grade 500",
            "unit": "MT"
        },
        {
            "item_code": "MAT-STE-002",
            "category": "materials",
            "item_name": "Structural Steel",
            "specification": "Grade S355",
            "unit": "MT"
        },
        {
            "item_code": "MAT-SAN-001",
            "category": "materials",
            "item_name": "Construction Sand",
            "specification": "Washed Sand",
            "unit": "m3"
        },
        {
            "item_code": "MAT-AGG-001",
            "category": "materials",
            "item_name": "Coarse Aggregate",
            "specification": "20 mm",
            "unit": "m3"
        },
        {
            "item_code": "MAT-COP-001",
            "category": "materials",
            "item_name": "Copper",
            "specification": "Refined Copper",
            "unit": "MT"
        },
        {
            "item_code": "MAT-ALU-001",
            "category": "materials",
            "item_name": "Aluminium",
            "specification": "Primary Aluminium",
            "unit": "MT"
        },

        # ---------- LABOUR ----------
        {
            "item_code": "LAB-CIV-001",
            "category": "labour",
            "item_name": "Civil Mason",
            "specification": "Skilled Labour",
            "unit": "man-day"
        },
        {
            "item_code": "LAB-STE-001",
            "category": "labour",
            "item_name": "Steel Fixer",
            "specification": "Skilled Labour",
            "unit": "man-day"
        },
        {
            "item_code": "LAB-ELE-001",
            "category": "labour",
            "item_name": "Electrician",
            "specification": "Skilled Labour",
            "unit": "man-day"
        },
        {
            "item_code": "LAB-MEC-001",
            "category": "labour",
            "item_name": "Mechanical Fitter",
            "specification": "Skilled Labour",
            "unit": "man-day"
        },
        {
            "item_code": "LAB-WEL-001",
            "category": "labour",
            "item_name": "Welder",
            "specification": "Certified Welder",
            "unit": "man-day"
        },

        # ---------- EQUIPMENT ----------
        {
            "item_code": "EQP-BOI-001",
            "category": "equipment",
            "item_name": "Industrial Boiler",
            "specification": "Steam Boiler",
            "unit": "unit"
        },
        {
            "item_code": "EQP-CHI-001",
            "category": "equipment",
            "item_name": "Industrial Chiller",
            "specification": "Water Cooled",
            "unit": "unit"
        },
        {
            "item_code": "EQP-AIR-001",
            "category": "equipment",
            "item_name": "Air Compressor",
            "specification": "Oil Free",
            "unit": "unit"
        },
        {
            "item_code": "EQP-TRF-001",
            "category": "equipment",
            "item_name": "Power Transformer",
            "specification": "Distribution Transformer",
            "unit": "unit"
        },
        {
            "item_code": "EQP-CTW-001",
            "category": "equipment",
            "item_name": "Cooling Tower",
            "specification": "Industrial Cooling Tower",
            "unit": "unit"
        },

        # ---------- CONSTRUCTION INDICES ----------
        {
            "item_code": "IDX-CON-001",
            "category": "indices",
            "item_name": "Construction Cost Index",
            "specification": "National Construction Index",
            "unit": "index"
        },
        {
            "item_code": "IDX-MAT-001",
            "category": "indices",
            "item_name": "Building Material Price Index",
            "specification": "National Material Index",
            "unit": "index"
        },
        {
            "item_code": "IDX-LAB-001",
            "category": "indices",
            "item_name": "Construction Labour Cost Index",
            "specification": "National Labour Index",
            "unit": "index"
        }
    ]

    # Insert new catalogue items without overwriting existing records
    for item in global_rate_catalogue:
        await db.rate_catalog.update_one(
            {"item_code": item["item_code"]},
            {
                "$setOnInsert": {
                    **item,
                    "active": True,
                    "created_at": datetime.now(timezone.utc).isoformat()
                }
            },
            upsert=True
        )
    logging.info("Global Rate Database indexes initialized")

    logging.info(
        "Global rate catalogue initialized: %s items",
        len(global_rate_catalogue)
    )


    


origins = [
    "http://localhost:3000",
    "https://constructionestimator.vercel.app",
    "https://constructionestimator-virid.vercel.app"
]
api_router = APIRouter(prefix="/api")
# ---------- Models ----------
class ProjectInputs(BaseModel):
    model_config = ConfigDict(extra="allow")
    # Step 1 - Project Identification
    project_name: str = "Chocolate & Bakery Manufacturing Plant"
    project_type: str = "Greenfield"           # Greenfield / Brownfield / Retrofit
    industry_type: str = "FMCG"                 # Food / FMCG / Warehouse / Process Building
    product_category: str = "Chocolate"   # Chocolate Plant / Biscuit Plant / ...
    location_city: str = "Opava"
    location_country: str = "Czech Republic"
    region: str = "MEU"                      # Stage 2 region                   # Stage 3 world/continent
    location_tier: str = "Metro"                # Metro / Non-Metro / Remote
    # Step 2 - geometry
    building_type: str = "Industrial Building (RCC + PEB)"
    length_m: float = 185.0
    width_m: float = 24.0
    height_m: float = 7
    num_floors: int = 1
    bay_spacing_m: float = 8.0
        # Finished Goods (FG) Warehouse Selection
    
    # Finished Goods Warehouse Selection
    fg_warehouse_type: str = ""

    # Chocolate FG Warehouse Geometry
    fg_wh_chocolate_length_m: Optional[float] = 50.0
    fg_wh_chocolate_width_m: Optional[float] = 24.0
    fg_wh_chocolate_height_m: Optional[float] = 14.0
    fg_wh_chocolate_num_floors: int = 1

    # Bakery FG Warehouse Geometry
    fg_wh_bakery_length_m: Optional[float] = 50.0
    fg_wh_bakery_width_m: Optional[float] = 24.0
    fg_wh_bakery_height_m: Optional[float] = 14.0
    fg_wh_bakery_num_floors: int = 1

    # Raw Material Warehouse
    rm_wh_length_m: Optional[float] = 50.0
    rm_wh_width_m: Optional[float] = 24.0
    rm_wh_height_m: Optional[float] = 14.0
    rm_wh_num_floors: int = 1
    rm_wh_optimize_columns: str = "No"
    rm_wh_bay_spacing_m: Optional[float] = None
    rm_wh_climate_controlled: bool = False

    building_components: List[str] = Field(default_factory=lambda: [
    "Admin Building","RM Warehouse","Production Floor","Utilities Block","Territory Packaging Hall","R&D Center",
    ])
    # Step 3 - structural & site
    
    sbc_soil_type: str = "Soft"           # Bearing capacity type               # Hard / Medium / Soft
    foundation_type: List[str] = Field(default_factory=lambda: ["Isolated Footing"])
    column_type: str = "RCC"
    roof_type: str = "RCC Slab"
    roof_types_by_floor: List[List[str]] = Field(default_factory=lambda: [["RCC Slab"]])
    seismic_zone: str = "Zone 0 (Very Low)"
    wind_zone: str = "Zone 2"
    wind_speed_ms: float = 45.0
    gwt_depth: str = "Medium (3-8 m)"
    # Step 4 - utilities & process
    utility_scope: List[str] = Field(default_factory=lambda: [
        "Boiler House", "Chiller Plant", "HVAC System", "Air Compressors",
        "WTP", "Fire Fighting System", "Electrical Substation",
    ])
    production_capacity_tpd: float = 120.0
    annual_output_mt: float = 36000.0
    # Chocolate-specific
    cooling_tunnel_load_tr: float = 180.0
    
    humidity_controlled_pct: float = 40.0  # Backward compatibility
    humidity_controlled_min_pct: float = 40.0
    humidity_controlled_max_pct: float = 60.0
    chocolate_storage_temp_c: float = 19.0
    process_hot_water_lph: float = 2500.0
    # Biscuit-specific
    oven_capacity_kg_hr: float = 1200.0
    fuel_type: str = "PNG"                      # PNG / LPG / Diesel / Biomass
    baking_line_qty: int = 2
    compressed_air_demand_cfm: float = 1500.0
    dust_collection_required: bool = True
    cooling_conveyor_load: str = "Standard"
    # Step 5 - infra & site
    include_roads: bool = True
    include_landscaping: bool = True
    include_fence: bool = True
    land_area_sqm: float = 8880.0
    ground_coverage_pct: float = 58.0
    far_fsi: float = 1.2
    water_availability: str = "Municipal + Borewell"
    grid_reliability: str = "Good"
    ambient_temp_range: str = "Temperate (5°C - 30°C)"
    relative_humidity_pct: float = 70.0
    # Employee & Staff Facilities
    male_employees: int = 0
    female_employees: int = 0
    num_employees: int = 0
    special_work_clothing: str = "Yes"
    work_shoes_required: str = "Yes" 
    
    @model_validator(mode="after")
    def calculate_site_areas(self):
        self.far_fsi = 1.2
        
        land_area = self.land_area_sqm
        is_warehouse = str(self.product_category or "").strip() == "Warehouse"
        if not math.isfinite(self.height_m) or self.height_m <= 0:
            raise ValueError("Building Height must be greater than 0.")
        if self.num_floors < 1:
            raise ValueError("Number of Floors must be at least 1.")
        if not math.isfinite(self.bay_spacing_m) or self.bay_spacing_m <= 0:
            raise ValueError("Bay Spacing must be greater than 0.")
        if is_warehouse:
            warehouse_type = str(self.fg_warehouse_type or "").strip()
            minimum_area = 0.0
            if warehouse_type in ("Chocolate", "Combo"):
                chocolate_length = float(self.fg_wh_chocolate_length_m or 0)
                chocolate_width = float(self.fg_wh_chocolate_width_m or 0)
                if not math.isfinite(chocolate_length) or chocolate_length <= 0:
                    raise ValueError("FG Chocolate Warehouse Length must be greater than 0.")
                if not math.isfinite(chocolate_width) or chocolate_width <= 0:
                    raise ValueError("FG Chocolate Warehouse Width must be greater than 0.")
                minimum_area += chocolate_length * chocolate_width
            if warehouse_type in ("Bakery", "Combo"):
                bakery_length = float(self.fg_wh_bakery_length_m or 0)
                bakery_width = float(self.fg_wh_bakery_width_m or 0)
                if not math.isfinite(bakery_length) or bakery_length <= 0:
                    raise ValueError("FG Bakery Warehouse Length must be greater than 0.")
                if not math.isfinite(bakery_width) or bakery_width <= 0:
                    raise ValueError("FG Bakery Warehouse Width must be greater than 0.")
                minimum_area += bakery_length * bakery_width
            minimum_area *= 2
        else:
            length = self.length_m
            width = self.width_m
            components = self.building_components or []
            warehouse_type = str(self.fg_warehouse_type or "").strip()
            if not math.isfinite(length) or length <= 0:
                raise ValueError("Length must be greater than 0.")

            if not math.isfinite(width) or width <= 0:
                raise ValueError("Width must be greater than 0.")

            minimum_area = length * width * max(1, self.num_floors)

            if "RM Warehouse" in components:
                rm_length = float(self.rm_wh_length_m or 0)
                rm_width = float(self.rm_wh_width_m or 0)
                if not math.isfinite(rm_length) or rm_length <= 0:
                    raise ValueError("RM Warehouse Length must be greater than 0.")
                if not math.isfinite(rm_width) or rm_width <= 0:
                    raise ValueError("RM Warehouse Width must be greater than 0.")

                minimum_area += (
                rm_length * rm_width * max(1, self.rm_wh_num_floors)
            )

            if warehouse_type in ("Chocolate", "Combo"):
               minimum_area += (
                float(self.fg_wh_chocolate_length_m or 0)
                * float(self.fg_wh_chocolate_width_m or 0)
            )

            if warehouse_type in ("Bakery", "Combo"):
                minimum_area += (
                float(self.fg_wh_bakery_length_m or 0)
                * float(self.fg_wh_bakery_width_m or 0)
            )

            minimum_area *= 2

        if not math.isfinite(land_area) or land_area <= 0:
            raise ValueError("Land Area must be greater than 0.")

        if minimum_area > 0 and land_area < minimum_area:
            raise ValueError(
                f"Land Area must be at least {minimum_area:g} m² "
                "(Built-up Area)."
            )

        return self



    @model_validator(mode="after")
    def validate_employee_counts(self):
        if min(
            self.male_employees,
            self.female_employees,
            self.num_employees,
        ) < 0:
            raise ValueError(
                "Employee counts cannot be negative."
            )

        if (
            self.male_employees + self.female_employees
            != self.num_employees
        ):
            raise ValueError(
                "Male Employees + Female Employees must equal "
                "Total Employees."
            )

        return self
    
    
    @model_validator(mode="after")
    def validate_humidity_range(self):
        minimum = float(self.humidity_controlled_min_pct)
        maximum = float(self.humidity_controlled_max_pct)

        if not (40 <= minimum <= 100):
            raise ValueError(
                "Minimum controlled humidity must be between 40 and 100."
            )

        if not (minimum <= maximum <= 100):
            raise ValueError(
                "Maximum controlled humidity must be greater than or equal to "
                "minimum humidity and cannot exceed 100."
            )

        return self

    
    
    @model_validator(mode="before")
    @classmethod
    def validate_fg_warehouse_dimensions(cls, data):
        if not isinstance(data, dict):
            raise ValueError(
        "Project inputs must be a valid object."
    )

        warehouse_type = str(
            data.get("fg_warehouse_type", "") or ""
        ).strip()

        if warehouse_type not in ("", "Chocolate", "Bakery", "Combo", "None"):
            raise ValueError("Select a valid FG Warehouse Type.")

        warehouse_checks = []

        if warehouse_type in ("Chocolate", "Combo"):
            warehouse_checks.extend([
                ("fg_wh_chocolate_length_m", "Chocolate FG Warehouse Length", 50.0),
                ("fg_wh_chocolate_width_m", "Chocolate FG Warehouse Width", 24.0),
                ("fg_wh_chocolate_height_m", "Chocolate FG Warehouse Height", 14.0),
            ])

        if warehouse_type in ("Bakery", "Combo"):
            warehouse_checks.extend([
                ("fg_wh_bakery_length_m", "Bakery FG Warehouse Length", 50.0),
                ("fg_wh_bakery_width_m", "Bakery FG Warehouse Width", 24.0),
                ("fg_wh_bakery_height_m", "Bakery FG Warehouse Height", 14.0),
            ])

        for field, label, default_value in warehouse_checks:
            value = data.get(field, default_value)

            try:
                numeric_value = float(value)
            except (TypeError, ValueError):
                raise ValueError(f"{label} must be greater than 0.")

            if not math.isfinite(numeric_value) or numeric_value <= 0:
                raise ValueError(f"{label} must be greater than 0.")

        return data

    

class Estimate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    inputs: Dict[str, Any]
    result: Dict[str, Any]
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())



# ---------- Live commodity / material index ----------
_rate_index_cache: Dict[str, Any] = {"ts": 0, "data": None}

async def get_live_rate_index() -> Dict[str, Any]:
    """Fetch live copper price (USD/lb) from api.gold-api.com as a proxy for
    construction material cost index. Copper is a well-established leading
    indicator for steel + electrical + HVAC costs. Free, keyless endpoint.
    Cache 30 min. Fallback to gold, then to baseline."""
    import time
    now = time.time()
    if _rate_index_cache["data"] and now - _rate_index_cache["ts"] < 1800:
        return _rate_index_cache["data"]

    # Baseline copper price (USD/lb, COMEX HG) - anchors the index at 1.00.
    # Updated to the 2026 copper market (~$4.85/lb) from the old $4.50 anchor.
    BASELINE_COPPER_USD_LB = 4.85
    BASELINE_GOLD_USD_OZ   = 3300.0
    data = {"source": "fallback", "commodity": "copper",
            "price": BASELINE_COPPER_USD_LB, "price_unit": "USD/lb",
            "material_index": 1.00, "delta_pct": 0.0,
            "fetched_at": datetime.now(timezone.utc).isoformat()}

    async def _try(url: str, symbol: str, baseline: float, unit: str):
        async with httpx.AsyncClient(timeout=6.0) as c:
            r = await c.get(url)
            if r.status_code != 200:
                return None
            j = r.json()
            price = float(j.get("price") or 0)
            if price <= 0:
                return None
            idx = max(0.80, min(1.35, price / baseline))
            return {
                "source": "api.gold-api.com",
                "commodity": symbol,
                "price": round(price, 4),
                "price_unit": unit,
                "material_index": round(idx, 4),
                "delta_pct": round((idx - 1.0) * 100, 2),
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }

    try:
        d = await _try("https://api.gold-api.com/price/HG", "copper", BASELINE_COPPER_USD_LB, "USD/lb")
        if not d:
            d=None
        if d:
            data = d
    except Exception as e:
        logging.warning(f"Rate-index API failed, using fallback: {e}")

    _rate_index_cache["data"] = data
    _rate_index_cache["ts"] = now
    return data


# ---------- Fine-grained input multipliers ----------
FOUNDATION_M   = {"Isolated Footing": 0.90, "Raft Foundation": 1.00, "Pile Foundation": 1.28, "Engineering Fill": 1.10}
SBC_M          = {"Hard": 1.14,"Soft": 0.92}
GWT_M          = {"Shallow (<3 m)": 1.18, "Medium (3-8 m)": 1.05, "Deep (>8 m)": 1.00}
WIND_ZONE_M    = {"Zone 1 (Low)": 0.96, "Zone 2": 1.00, "Zone 3": 1.05, "Zone 4 (High)": 1.10, "Zone 5 (Cyclonic)": 1.18}
SEISMIC_ZONE_M = {"Zone 0 (Very Low)": 0.97, "Zone I": 1.00, "Zone II": 1.03, "Zone III": 1.06, "Zone IV": 1.10, "Zone V (High)": 1.16}
ROOF_M         = {"PEB + Insulated Panel": 1.00, "RCC Slab": 1.22, "Metal Deck + Insulation": 1.05}
COLUMN_M       = {"RCC": 1.12, "Steel": 1.00, "RCC+Steel": 1.18}
FUEL_M         = {"PNG": 1.00, "LPG": 1.08, "Diesel": 1.15, "Biomass": 0.92, "Electric": 1.28}
GRID_DG_ADD    = {"Excellent": 0.00, "Good": 0.02, "Average": 0.06, "Poor (frequent outages)": 0.12}
WATER_AVAIL_M  = {"Municipal": 0.85, "Municipal + Borewell": 1.00, "Borewell": 1.08, "Tanker": 1.20, "Recycled + Fresh": 1.10, "Limited": 1.25}
AMBIENT_HVAC_M = {"Tropical (25°C - 40°C)": 1.15, "Temperate (5°C - 30°C)": 1.00, "Cold (-10°C - 15°C)": 1.08, "Hot Arid (30°C - 48°C)": 1.20, "Cool Temperate (0°C - 22°C)": 1.05}
BUILDING_TYPE_M= {"RCC Industrial Building": 1.10, "Industrial Building (RCC + PEB)": 1.00, "Warehouse-PEB": 0.82}
PROJECT_TYPE_M = {"Greenfield": 1.00, "Brownfield / Expansion": 0.94}
INDUSTRY_TYPE_M= { "FMCG": 0.92}
CONVEYOR_M     = {"Light": 0.94, "Standard": 1.00, "Heavy Duty": 1.15}

# ---------- Employee & Staff Facilities ----------
# ---------- Employee & Staff Facilities ----------
# ---------- Employee & Staff Facilities ----------

def calculate_employee_facilities(inp: ProjectInputs) -> Dict[str, Any]:
    admin_building_selected = "Admin Building" in (inp.building_components or [])

    male = max(0, int(inp.male_employees or 0)) if admin_building_selected else 0
    female = max(0, int(inp.female_employees or 0)) if admin_building_selected else 0
    employees = male + female

    clothing = str(inp.special_work_clothing or "Yes").strip().lower() == "yes"
    shoes = str(inp.work_shoes_required or "Yes").strip().lower() == "yes"
    canteen= str(inp.canteen_dining_required or "No").strip().lower() == "yes"
    country = str(inp.location_country or "").strip()


    if employees <= 0:
        return {
            "employees": 0, "male": 0, "female": 0, "lockers": 0,
            "changing_area_sqm": 0, "locker_area_sqm": 0,
            "shoe_storage_area_sqm": 0, "total_area_sqm": 0,
            "seating": 0, "street_shoe_storage_positions": 0,
            "work_shoe_storage_positions": 0, "items": [],
            "estimated_cost": 0, "cost_breakdown": {},
            "design_basis": ("Admin Building not selected"
                             if not admin_building_selected
                             else "No employees entered"
                             ),
            "facility_scope_status": (
                "Employee facilities excluded because Admin Building is not selected"
                if not admin_building_selected
                else "No employee facility scope generated"
                ),
            "locker_dimension_m": {"width": 0.30, "depth": 0.50},
            "locker_dimension_basis": "Germany ASR A4.1 reference module; verify local requirement",
            "shoe_storage_dimension_m": None, "shoe_storage_modules": 0,
            "shoe_storage_basis": "Not required", "changing_room_zones": 0,
            "changing_room_doors": 0, "privacy_partitions": 0,
            "wet_area_scope": "Not automatically assumed; no shower/wet-area input is provided",
            "fire_safety_scope": "Not applicable",
            "hvac_scope": "Not applicable",
        }

    lockers = employees * 2

    # Individual locker module. Germany ASR A4.1 provides a 0.30 m x 0.50 m
    # reference locker footprint; other countries are treated as planning basis
    # unless a verified local dimensional requirement is available.
    locker_width_m = 0.30
    locker_depth_m = 0.50
    locker_area = lockers * locker_width_m * locker_depth_m
    locker_dimension_basis = (
        "Germany ASR A4.1 reference module"
        if country == "Germany"
        else "Planning module; verify local requirement"
    )

    # Changing-room movement area.
    # The rate is deliberately initialized before any country branching so
    # movement_area can never be undefined.
    movement_rate = 0.50
    rule_basis = "0.50 m²/user planning basis"

    if country == "Canada":
        movement_rate = 0.40
        rule_basis = "Canada regulatory benchmark: 0.40 m²/user"
    elif country == "Germany":
        movement_rate = 0.50
        rule_basis = "Germany ASR A4.1: 0.50 m²/user"

    movement_area = employees * movement_rate if clothing else 0.0
    changing_area = movement_area

    # Seating is required only when a dedicated changing room is provided.
    seating = math.ceil(employees / 4) if clothing else 0

    # Separate storage positions for street shoes and work shoes/boots.
    shoe_width_m = 0.30 if shoes else 0.0
    shoe_depth_m = 0.35 if shoes else 0.0
    shoe_storage_modules = 2 if shoes else 0
    shoe_storage_area = (
        employees * shoe_width_m * shoe_depth_m * shoe_storage_modules
    )
    shoe_storage_basis = (
        "Planning module; verify local requirement" if shoes else "Not required"
    )

    street_shoe_positions = employees if shoes else 0
    work_shoe_positions = employees if shoes else 0

    # The total facility area represents clear changing movement plus
    # locker and shoe-storage footprints. It does NOT enlarge the plant
    # footprint automatically; the facilities are located within the
    # Admin Building.
    total_area = changing_area + locker_area + shoe_storage_area

    # Country-specific employee-facility rates from rate_data.py.
    # These rates are now the explicit cost basis for the employee-facility scope.
    rates = get_employee_facility_rates(country)
    cost_civil_finish = round(total_area * rates["civil_finish"], 2)
    cost_mep = round(total_area * rates["mep"], 2)
    cost_lockers = round(lockers * rates["locker"], 2)
    cost_shoe_storage = round((street_shoe_positions + work_shoe_positions) * rates["shoe_rack"], 2) if shoes else 0
    cost_benches = round(seating * rates["bench"], 2)
    estimated_cost = round(cost_civil_finish + cost_mep + cost_lockers + cost_shoe_storage + cost_benches, 2)
    cost_breakdown = {
        "civil_finish": cost_civil_finish, "mep_fitout": cost_mep,
        "locker_procurement": cost_lockers, "shoe_storage": cost_shoe_storage,
        "benches_seating": cost_benches, "total": estimated_cost,
        "rates_country": country,
        "rate_per_sqm_facility": round(estimated_cost / total_area, 2) if total_area > 0 else 0,
    }

    items = [
        {"item": "Individual Employee Lockers", "quantity": lockers, "unit": "No."},
        {"item": "Male Employee Lockers", "quantity": male, "unit": "No."},
        {"item": "Female Employee Lockers", "quantity": female, "unit": "No."},
        {"item": "Locker Storage Area", "quantity": round(locker_area, 2), "unit": "m²"},
        {"item": "Employee Facility Floor Finish", "quantity": round(total_area, 2), "unit": "m²"},
        {"item": "Employee Facility Ceiling Finish", "quantity": round(total_area, 2), "unit": "m²"},
        {"item": "Employee Facility Lighting", "quantity": round(total_area, 2), "unit": "m² planning area"},
        {"item": "Employee Facility Electrical", "quantity": round(total_area, 2), "unit": "m² planning area"},
    ]

    if shoes:
        items.extend([
            {"item": "Outside / Street Shoe Storage", "quantity": street_shoe_positions, "unit": "Employee positions"},
            {"item": "Non-Marking Work Shoe / Boot Storage", "quantity": work_shoe_positions, "unit": "Employee positions"},
            {"item": "Shoe Storage Planning Area", "quantity": round(shoe_storage_area, 2), "unit": "m²"},
        ])

    if clothing:
        male_room = 1 if male > 0 else 0
        female_room = 1 if female > 0 else 0
        changing_rooms = male_room + female_room
        doors = changing_rooms
        privacy_partitions = max(0, changing_rooms - 1)

        items.extend([
            {"item": "Changing Room Zones", "quantity": changing_rooms, "unit": "No."},
            {"item": "Changing Room Doors", "quantity": doors, "unit": "No."},
        ])

        if privacy_partitions:
            items.append({
                "item": "Privacy / Gender Separation Partition",
                "quantity": privacy_partitions,
                "unit": "No."
            })

        items.extend([
            {"item": "Mechanical / Natural Ventilation Scope", "quantity": round(total_area, 2), "unit": "m² served area"},
            {"item": "Emergency / General Lighting Scope", "quantity": round(total_area, 2), "unit": "m² served area"},
            {"item": "Electrical Power / Small-Power Scope", "quantity": round(total_area, 2), "unit": "m² served area"},
            {"item": "Fire & Life Safety Coordination", "quantity": 1, "unit": "LS"},
            {"item": "Emergency Egress / Access Coordination", "quantity": 1, "unit": "LS"},
            {"item": "Room Construction / Finishes Coordination", "quantity": 1, "unit": "LS"},
        ])

    return {
        "employees": employees,
        "male": male,
        "female": female,
        "lockers": lockers,
        "changing_area_sqm": round(changing_area, 2),
        "locker_area_sqm": round(locker_area, 2),
        "shoe_storage_area_sqm": round(shoe_storage_area, 2),
        "total_area_sqm": round(total_area, 2),
        "seating": seating,
        "street_shoe_storage_positions": street_shoe_positions,
        "work_shoe_storage_positions": work_shoe_positions,
        "estimated_cost": estimated_cost,
        "cost_breakdown": cost_breakdown,
        "locker_sections": 2 if clothing else 1,
        "locker_dimension_m": {
            "width": locker_width_m,
            "depth": locker_depth_m,
        },
        "locker_dimension_basis": locker_dimension_basis,
        "shoe_storage_dimension_m": (
            {"width": shoe_width_m, "depth": shoe_depth_m} if shoes else None
        ),
        "shoe_storage_modules": shoe_storage_modules,
        "shoe_storage_basis": shoe_storage_basis,
        "changing_room_zones": (
            (1 if male > 0 else 0) + (1 if female > 0 else 0)
            if clothing else 0
        ),
        "changing_room_doors": (
            (1 if male > 0 else 0) + (1 if female > 0 else 0)
            if clothing else 0
        ),
        "privacy_partitions": (
            max(
                0,
                ((1 if male > 0 else 0) + (1 if female > 0 else 0)) - 1
            )
            if clothing else 0
        ),
        "facility_location": "Admin Building",
        "design_basis": rule_basis,
        "facility_scope_status": (
            "Calculated planning scope; statutory requirements and detailed engineering govern final design"
        ),
        "wet_area_scope": (
            "Not automatically assumed; no shower/wet-area input is provided"
        ),
        "fire_safety_scope": (
            "Included as coordination scope; final equipment quantities require building/fire-code design"
        ),
        "hvac_scope": (
            "Area served reported; equipment capacity requires engineering design inputs"
        ),
        "items": items,
    }

# ---------- Canonical utility scope mapping ----------
# UI labels are mapped to the actual utility-system basket used for costing.
UTILITY_SCOPE_MAP = {
    "Boiler House": "Steam & Boiler System",
    "Steam Distribution": "Steam & Boiler System",
    "Chiller Plant": "Refrigeration / Cold Chain",
    "HVAC System": "HVAC",
    "Air Compressors": "Compressed Air System",
    "Process Piping": "Utility Piping",
    "WTP": "Water Supply System",
    "Water Treatment Plant": "Water Supply System",
    "Fire Fighting System": "Fire Fighting System",
    "Electrical Substation": "Electrical Infrastructure",
    "DG Backup": "Electrical Infrastructure",
    "Solar Plant": "Electrical Infrastructure",
    "IT/OT System": "IT/OT System",
    "BMS/EMS": "IT/OT System",
    "WMS": "IT/OT System",
    "Warehouse Management System": "IT/OT System",
    "Wastewater Treatment": "Wastewater Treatment",
    "WWTP": "Wastewater Treatment",
    "Steam & Boiler System": "Steam & Boiler System",
    "Refrigeration / Cold Chain": "Refrigeration / Cold Chain",
    "Compressed Air System": "Compressed Air System",
    "Water Supply System": "Water Supply System",
    "Electrical Infrastructure": "Electrical Infrastructure",
    "HVAC": "HVAC",
    "Utility Piping": "Utility Piping",
    "Fire Fighting System": "Fire Fighting System",
    "IT/OT System": "IT/OT System",
    "Wastewater Treatment": "Wastewater Treatment",
}

# ---------- Benchmark basket / scope allocation ----------
# The country factors in rate_data are calibrated at 1500 kg/m².
# The "others_pct" basket contains warehouse/ASRS, EPCM, statutory,
# safety/owner scope and the benchmark contingency. We separate those
# pieces so the user's contingency is applied exactly once.
BENCHMARK_CONTINGENCY_RATE = 0.048
OTHER_SCOPE_WEIGHTS = {
    "Warehouse / ASRS": 0.4045885097,
    "EPCM & Project Management": 0.2879718217,
    "Permits & Insurance / Statutory": 0.0173735066,
    "Safety & Working Dynamics": 0.1856347279,
    "External / Site Development": 0.1044314341,
}

# Product-specific utility intensity is applied to the utility basket,
# not to civil construction. Inputs supplied by the user further refine
# the applicable process systems.
PRODUCT_UTILITY_INTENSITY = {
    "Chocolate": {
        "Refrigeration / Cold Chain": 1.20,
        "HVAC": 1.10,
        "Utility Piping": 1.08,
        "Steam & Boiler System": 1.05,
    },
    "Bakery + Chocolate Combo": {
        "Refrigeration / Cold Chain": 1.18,
        "HVAC": 1.10,
        "Utility Piping": 1.08,
        "Steam & Boiler System": 1.08,
    },
    "Bakery": {
        "Steam & Boiler System": 1.16,
        "Compressed Air System": 1.06,
        "HVAC": 1.08,
        "Refrigeration / Cold Chain": 0.92,
    },
    "Warehouse": {
        "Refrigeration / Cold Chain": 0.70,
        "HVAC": 0.65,
        "Steam & Boiler System": 0.60,
        "Compressed Air System": 0.70,
        "Utility Piping": 0.75,
    },
}

def _safe_factor(value: Any, default: float = 1.0) -> float:
    try:
        x = float(value)
        return x if math.isfinite(x) and x > 0 else default
    except Exception:
        return default

def _market_factor_set(inp: ProjectInputs) -> Dict[str, Any]:
    """Resolve country + city discipline factors without double-counting."""
    country = str(inp.location_country or "").strip()
    region = str(inp.region or "").strip()

    country_data = get_country_cost_factors(country)
    country_known = country in COUNTRY_COST_FACTORS

    # Region is used as the market-family fallback/validation layer.
    region_data = REGION_MULTIPLIERS.get(region, {})
    region_country = region_data.get(country)
    if not country_known and region_country is not None:
        # REGION_MULTIPLIERS may be a legacy scalar or a material/labour dict.
        if isinstance(region_country, dict):
            blended = (
                0.70 * _safe_factor(region_country.get("material"))
                + 0.30 * _safe_factor(region_country.get("labour"))
            )
        else:
            blended = _safe_factor(region_country)
        country_data = {
            "csa_factor": blended,
            "util_factor": blended,
            "others_pct": 0.60,
        }

    requested_city = city_factor_lookup(inp.location_city)
    benchmark_city = get_benchmark_city_factors(country)

    # City data are stored as raw indices. Divide by the country's
    # benchmark-city index so the benchmark city remains exactly 1.00.
    city_rel = {}
    for discipline in ("civil", "mechanical", "electrical", "labour"):
        if not requested_city.get("matched", False):
            city_rel[discipline] = 1.0
            continue

    req = _safe_factor(requested_city.get(discipline))
    bench = _safe_factor(benchmark_city.get(discipline))

    city_rel[discipline] = req / bench if bench else 1.0

    # Blend city material + labour separately by discipline.
    civil_city = (0.70 * city_rel.get("civil", 1.0)+ 0.30 * city_rel.get("labour", 1.0))
    mech_city = 0.70 * city_rel.get("mechanical", 1.0) + 0.30 * city_rel.get("labour", 1.0)
    elec_city = 0.70 * city_rel.get("electrical", 1.0) + 0.30 * city_rel.get("labour", 1.0)

    return {
        "country": country,
        "region": region,
        "country_data": country_data,
        "country_known": country_known,
        "city_requested": requested_city,
        "city_benchmark": benchmark_city,
        "city_relative": city_rel,
        "civil_city": civil_city,
        "mechanical_city": mech_city,
        "electrical_city": elec_city,
    }

def _relative_structural_factor(inp: ProjectInputs,bay_spacing_override: Optional[float] = None,) -> float:
    """Apply structural inputs as a ratio to the estimator's reference case."""
    def raw_factor(
        foundation_type, sbc, gwt, wind, seismic, column, roof_type, building_type,
        bay_spacing, wind_speed, far_fsi, num_floors, roof_types_by_floor
    ):
        foundation = FOUNDATION_M.get(foundation_type, 1.0)
        raw = (
            foundation
            * SBC_M.get(sbc, 1.0)
            * GWT_M.get(gwt, 1.0)
            * WIND_ZONE_M.get(wind, 1.0)
            * SEISMIC_ZONE_M.get(seismic, 1.0)
            * COLUMN_M.get(column, 1.0)
        )
        roof_m = ROOF_M.get(roof_type, 1.0)
        if roof_types_by_floor:
            vals = []
            for floor in range(max(1, num_floors)):
                roofs = roof_types_by_floor[floor] if floor < len(roof_types_by_floor) else [roof_type]
                roofs = roofs or [roof_type]
                vals.append(sum(ROOF_M.get(r, 1.0) for r in roofs) / len(roofs))
            roof_m = sum(vals) / len(vals)
        raw *= roof_m * BUILDING_TYPE_M.get(building_type, 1.0)
        raw *= (8.0 / max(2.0, bay_spacing)) ** 0.15
        raw *= 1.0 + max(0.0, (wind_speed - 24.0) * 0.008)
        raw *= 1.0 + max(0.0, (far_fsi - 1.5) * 0.06)
        return raw ** (1.0 / 2.5)

    requested = raw_factor(
        inp.foundation_type[0] if inp.foundation_type else "Isolated Footing",
        inp.sbc_soil_type, inp.gwt_depth, inp.wind_zone, inp.seismic_zone,
        inp.column_type, inp.roof_type, inp.building_type,
        bay_spacing_override if bay_spacing_override is not None else inp.bay_spacing_m,
        inp.wind_speed_ms, inp.far_fsi, inp.num_floors, inp.roof_types_by_floor,
    )
    reference = raw_factor(
        "Isolated Footing", "Soft", "Medium (3-8 m)", "Zone 2",
        "Zone 0 (Very Low)", "Steel", "PEB + Insulated Panel",
        "Industrial Building (RCC + PEB)", 8.0, 24.0, 1.2, 1,
        [["PEB + Insulated Panel"]],
    )
    return max(0.50, min(1.80, requested / reference if reference else 1.0))

def _relative_complexity_factor(inp: ProjectInputs) -> Tuple[float, List[str]]:
    raw = 1.0
    active = []
    for key, enabled in (inp.complexity or {}).items():
        if enabled and key in COMPLEXITY_FACTORS:
            raw *= COMPLEXITY_FACTORS[key]
            active.append(key)
    # The benchmark includes GMP + N+1, so only the delta from that
    # benchmark is applied to avoid compounding the same conditions twice.
    rel = raw / BENCHMARK_COMPLEXITY_M
    return max(0.60, min(1.80, rel)), active

def _product_utility_multiplier(
    inp: ProjectInputs,
    system_name: str,
    humidity_pct: Optional[float] = None,
) -> float:
    
    
    product = str(inp.product_category or "")
    base = PRODUCT_UTILITY_INTENSITY.get(product, {}).get(system_name, 1.0)

    if humidity_pct is None:
        humidity_pct = inp.humidity_controlled_pct

    # Preserve the existing process sizing inputs.
    if "chocolate" in product.lower() or "combo" in product.lower():
        if system_name == "Refrigeration / Cold Chain":
            base *= 1.0 + max(0.0, inp.cooling_tunnel_load_tr - 180.0) / 1800.0
        elif system_name == "HVAC":
            base *= 1.0 + max(0.0, humidity_pct - 40.0) / 1000.0
        elif system_name == "Steam & Boiler System":
            base *= 1.0 + max(0.0, inp.process_hot_water_lph - 2500.0) / 50000.0

    if any(t in product.lower() for t in ("biscuit", "bakery", "wafer", "cookie")):
        if system_name == "Steam & Boiler System":
            base *= 1.0 + max(0.0, inp.oven_capacity_kg_hr - 1200.0) / 20000.0
        elif system_name == "Compressed Air System":
            base *= 1.0 + max(0.0, inp.compressed_air_demand_cfm - 1500.0) / 15000.0

    return max(0.50, min(2.50, base))

def _system_scope_enabled(inp: ProjectInputs, canonical_name: str) -> bool:
    selected = {
        UTILITY_SCOPE_MAP[label]
        for label in (inp.utility_scope or [])
        if label in UTILITY_SCOPE_MAP
    }

    return canonical_name in selected

def compute_estimate(inp: ProjectInputs, live_index: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:

    employee_facilities = calculate_employee_facilities(inp)

    components = inp.building_components or []

    # --------------------------------------------------
    # WAREHOUSE AREA CALCULATIONS
    # --------------------------------------------------

    # RM Warehouse: include only when selected.
    rm_warehouse_area = 0.0

    if "RM Warehouse" in components:
        rm_warehouse_area = (
            float(inp.rm_wh_length_m or 0)
            * float(inp.rm_wh_width_m or 0)
            * max(1, inp.rm_wh_num_floors)
        )

    # FG Warehouse: controlled by FG Warehouse Type.
    fg_type = str(inp.fg_warehouse_type or "").strip()

    chocolate_area = 0.0
    bakery_area = 0.0

    if fg_type in ("Chocolate", "Combo"):
        chocolate_area = (
            float(inp.fg_wh_chocolate_length_m or 0)
            * float(inp.fg_wh_chocolate_width_m or 0)
            * max(1, inp.fg_wh_chocolate_num_floors)
        )

    if fg_type in ("Bakery", "Combo"):
        bakery_area = (
            float(inp.fg_wh_bakery_length_m or 0)
            * float(inp.fg_wh_bakery_width_m or 0)
            * max(1, inp.fg_wh_bakery_num_floors)
        )

    if str(inp.product_category or "").strip() == "Warehouse":
        built_up = (
            rm_warehouse_area
            + chocolate_area
            + bakery_area
        )
    else:
        built_up = (
            inp.length_m
            * inp.width_m
            * max(1, inp.num_floors)
        )
        # Combined area used only for cost-per-sqm calculations.
    if str(inp.product_category or "").strip() == "Warehouse":
        cost_area_sqm = chocolate_area + bakery_area
    else:
        cost_area_sqm = (
            built_up
            + rm_warehouse_area
            + chocolate_area
            + bakery_area
        )

    # --------------------------------------------------
    # MARKET AND ENGINEERING FACTORS
    # --------------------------------------------------

    market = _market_factor_set(inp)
    country_data = market["country_data"]

    floor_load_info = get_floor_load_multiplier(
        product_category=inp.product_category,
        country=inp.location_country,
    )

    floor_load_m = _safe_factor(
        floor_load_info.get("multiplier")
    )
    warehouse_floor_load_info = get_floor_load_multiplier(
        product_category="Warehouse",
        country=inp.location_country,
    )

    warehouse_floor_load_m = _safe_factor(
        warehouse_floor_load_info.get("multiplier")
    )

    tier_m = _safe_factor(
        LOCATION_FACTOR.get(inp.location_tier, 1.0)
    )
    structural_rel = _relative_structural_factor(inp)
    rm_warehouse_structural_rel = _relative_structural_factor(
        inp,
        float(getattr(inp, "rm_wh_bay_spacing_m", None) or 8.0)
        if str(getattr(inp, "rm_wh_optimize_columns", "No")).strip().lower() == "yes"
        else 8.0,
)

# FG Chocolate Warehouse structural factor
    chocolate_warehouse_structural_rel = _relative_structural_factor(
        inp,
        float(getattr(inp, "fg_wh_chocolate_bay_spacing_m", None) or 8.0)
        if str(getattr(inp, "fg_wh_chocolate_optimize_columns", "No")).strip().lower() == "yes"
        else 8.0,
)

# FG Bakery Warehouse structural factor
    bakery_warehouse_structural_rel = _relative_structural_factor(
        inp,
        float(getattr(inp, "fg_wh_bakery_bay_spacing_m", None) or 8.0)
        if str(getattr(inp, "fg_wh_bakery_optimize_columns", "No")).strip().lower() == "yes"
        else 8.0,
)
    complexity_rel, active_complexity = (
        _relative_complexity_factor(inp)
)

    project_type_rel = (
        1.0
        if inp.project_type == "Greenfield"
        else _safe_factor(
            PROJECT_TYPE_M.get(inp.project_type, 1.0)
        )
    )

    industry_rel = 1.0

    live_m = max(
        0.85,
        min(
            1.15,
            _safe_factor(
                (live_index or {}).get("material_index", 1.0)
            ),
        ),
    )

    # Live commodity index is reporting-only.
    cost_live_m = 1.0

    csa_factor = _safe_factor(
        country_data.get("csa_factor")
    )

    util_factor = _safe_factor(
        country_data.get("util_factor")
    )

    others_pct = max(
        0.0,
        float(country_data.get("others_pct", 0.60)),
    )

    civil_market_m = market["civil_city"]
    mech_market_m = market["mechanical_city"]
    elec_market_m = market["electrical_city"]

    # --------------------------------------------------
    # DIRECT CSA BASKET
    # --------------------------------------------------

    csa_base = USA_BASE_CSA * csa_factor

    csa_m = (
        floor_load_m
        * civil_market_m
        * structural_rel
        * complexity_rel
        * tier_m
        * project_type_rel
        * cost_live_m
    )
    if str(inp.product_category or "").strip() == "Warehouse":

        warehouse_common_m = (
            warehouse_floor_load_m
            * civil_market_m
            * complexity_rel
            * tier_m
            * project_type_rel
            * cost_live_m
        )

        csa_total = round(
            csa_base
            * warehouse_common_m
            * (
                rm_warehouse_area * rm_warehouse_structural_rel
                + chocolate_area * chocolate_warehouse_structural_rel
                + bakery_area * bakery_warehouse_structural_rel
            ),
            2,
        )

    else:
        csa_total = round(
            csa_base * built_up * csa_m,
            2,
        )

    civil_weights = {
        "Excavation": 0.055,
        "PCC (M10)": 0.025,
        "RCC Foundation (Raft)": 0.135,
        "Structural Steel (PEB)": 0.245,
        "RCC Superstructure": 0.150,
        "Roofing (Insulated Panel)": 0.075,
        "Flooring (Epoxy + PU)": 0.105,
        "Walls (Block + Plaster + Tile)": 0.115,
        "Plumbing & Sanitary": 0.095,
    }

    civil_scope_names = [
        name
        for name, *_ in CIVIL_ACTIVITIES
        if name in civil_weights
    ]

    weight_sum = (
        sum(civil_weights[n] for n in civil_scope_names)
        or 1.0
    )

    boq_rows: List[Dict[str, Any]] = []
    building_total = 0.0

    # --------------------------------------------------
    # WAREHOUSE CSA COSTS
    # --------------------------------------------------

    fg_warehouse_areas = []

    # RM Warehouse is separately costed for manufacturing projects.
    # Warehouse projects already include its area in built_up.
    if (
        inp.product_category != "Warehouse"
        and rm_warehouse_area > 0
    ):
        fg_warehouse_areas.append(
            ("RM Warehouse", rm_warehouse_area)
        )

    # FG warehouses are controlled by FG Warehouse Type.
    # Warehouse projects already include these areas in built_up.
    if inp.product_category != "Warehouse":

        if chocolate_area > 0:
            fg_warehouse_areas.append(
                ("FG Warehouse - Chocolate", chocolate_area)
            )

        if bakery_area > 0:
            fg_warehouse_areas.append(
                ("FG Warehouse - Bakery", bakery_area)
            )

    fg_warehouse_total = 0.0

    for warehouse_name, warehouse_area in fg_warehouse_areas:
        if warehouse_name == "RM Warehouse":
            warehouse_structural_rel = rm_warehouse_structural_rel

        elif warehouse_name == "FG Warehouse - Chocolate":
            warehouse_structural_rel = chocolate_warehouse_structural_rel

        else:
            warehouse_structural_rel = bakery_warehouse_structural_rel
        warehouse_csa_m = (
            warehouse_floor_load_m
            * civil_market_m
            * warehouse_structural_rel
            * complexity_rel
            * tier_m
            * project_type_rel
            * cost_live_m
    )
        warehouse_cost = round(
            csa_base * warehouse_area * warehouse_csa_m,2,
    )

        fg_warehouse_total += warehouse_cost

        boq_rows.append({
            "activity": warehouse_name,
            "unit": "m2",
            "quantity": round(warehouse_area, 2),
            "rate": round(
                warehouse_cost / warehouse_area,
                2,
            ),
            "amount": warehouse_cost,
            "category": "Warehouse / CSA",
            "cost_basis": (
                "Country CSA benchmark × warehouse built-up area "
                "× existing city and engineering factors"
            ),
        })

    direct_csa_total = round(
        csa_total + fg_warehouse_total,
        2,
    )

    building_total = round(
        building_total + fg_warehouse_total,
        2,
    )

    for activity, unit, _, category in CIVIL_ACTIVITIES:

        if activity not in civil_weights:
            continue

        amount = round(
            csa_total
            * civil_weights[activity]
            / weight_sum,
            2,
        )

        building_total += amount

        boq_rows.append({
            "activity": activity,
            "unit": unit,
            "quantity": 1,
            "rate": amount,
            "amount": amount,
            "category": category,
            "cost_basis": (
                "Country CSA basket × city × floor-load "
                "× engineering factors"
            ),
        })

    building_total = round(building_total, 2)

    # --------------------------------------------------
    # UTILITY BASKET
    # --------------------------------------------------

    utility_city_weight = (
        0.35 * mech_market_m
        + 0.35 * elec_market_m
        + 0.30 * market["civil_city"]
    )

    grid_reference = (
        1.0 + GRID_DG_ADD.get("Good", 0.0)
    )

    grid_requested = (
        1.0 + GRID_DG_ADD.get(inp.grid_reliability, 0.0)
    )

    utility_environment_m = (
        _safe_factor(
            FUEL_M.get(inp.fuel_type, 1.0)
        )
        * _safe_factor(
            WATER_AVAIL_M.get(
                inp.water_availability,
                1.0,
            )
        )
        * (
            _safe_factor(
                AMBIENT_HVAC_M.get(
                    inp.ambient_temp_range,
                    1.0,
                )
            )
            / _safe_factor(
                AMBIENT_HVAC_M.get(
                    "Temperate (5°C - 30°C)",
                    1.0,
                )
            )
        ) ** 0.35
        * (grid_requested / grid_reference)
    )

    utility_environment_m = max(
        0.65,
        min(1.60, utility_environment_m),
    )

    util_base = USA_BASE_UTIL * util_factor

    utility_rows = []
    utilities_total = 0.0

    product_key = str(inp.product_category or "")

    preset = INDUSTRY_PRESETS.get(
        product_key,
        {"utilities_pct": 0.50},
    )

    product_total_m = max(
        0.35,
        min(
            1.35,
            float(
                preset.get("utilities_pct", 0.50)
            ) / 0.63,
        ),
    )

    selected_systems = {
        name
        for name in UTILITY_SYSTEM_WEIGHTS
        if _system_scope_enabled(inp, name)
    }

    if selected_systems:

        raw_product = {
            name: _product_utility_multiplier(
                inp,
                name,
                humidity_pct=40.0,
            )
            for name in selected_systems
        }

        weighted_raw = sum(
            UTILITY_SYSTEM_WEIGHTS[name][0]
            * raw_product[name]
            for name in selected_systems
        )

        selected_weight = sum(
            UTILITY_SYSTEM_WEIGHTS[name][0]
            for name in selected_systems
        )

        product_normalizer = (
            weighted_raw / selected_weight
            if selected_weight
            else 1.0
        )

        for name, (
            weight,
            discipline,
            description,
        ) in UTILITY_SYSTEM_WEIGHTS.items():

            if name not in selected_systems:
                continue

            discipline_m = {
                "mechanical": mech_market_m,
                "electrical": elec_market_m,
                "civil": market["civil_city"],
            }.get(
                discipline,
                mech_market_m,
            )

            raw_product_m = raw_product[name]

            product_m = (
                raw_product_m / product_normalizer
                if product_normalizer
                else 1.0
            )

            humidity_factor = 1.0

            if name == "HVAC":

                ambient_humidity_factor = (
                    1.0
                    + max(
                        0.0,
                        inp.relative_humidity_pct - 70.0,
                    ) * 0.0025
                )

                minimum_rh = float(
                    inp.humidity_controlled_min_pct
                )

                maximum_rh = float(
                    inp.humidity_controlled_max_pct
                )

                humidity_band = (
                    maximum_rh - minimum_rh
                )

                dehumidification_factor = (
                    max(0.0, maximum_rh - 60.0)
                    * 0.0025
                )

                humidification_factor = (
                    max(0.0, 40.0 - minimum_rh)
                    * 0.0025
                )

                precision_factor = (
                    max(0.0, 20.0 - humidity_band)
                    * 0.005
                )

                controlled_humidity_factor = (
                    1.0
                    + dehumidification_factor
                    + humidification_factor
                    + precision_factor
                )

                humidity_factor = (
                    ambient_humidity_factor
                    * controlled_humidity_factor
                )

            # IMPORTANT:
            # Calculate every selected utility system.
            # Previously this calculation was inside the HVAC condition.
            amount = (
                util_base
                * built_up
                * weight
                * product_total_m
                * discipline_m
                * utility_environment_m
                * product_m
                * humidity_factor
                * tier_m
                * project_type_rel
                * complexity_rel
                * cost_live_m
            )

            amount = round(amount, 2)

            utilities_total += amount

            utility_rows.append({
                "name": name,
                "unit": "LS",
                "amount": amount,
                "discipline": discipline,
                "description": description,
                "country_factor": round(
                    util_factor,
                    4,
                ),
                "city_factor": round(
                    discipline_m,
                    4,
                ),
                "product_factor": round(
                    product_total_m
                    * product_m
                    * humidity_factor,
                    4,
                ),
            })

    utilities_total = round(
        utilities_total,
        2,
    )

    if utilities_total > 0:

        boq_rows.append({
            "activity": "Utilities & Process Systems",
            "unit": "LS",
            "quantity": 1,
            "rate": utilities_total,
            "amount": utilities_total,
            "category": "Utilities",
            "scope": utility_rows,
            "cost_basis": (
                "Country utility basket × discipline city factors "
                "× product/process factors"
            ),
        })

    # --------------------------------------------------
    # NON-DIRECT PROJECT BASKET
    # --------------------------------------------------

    direct_total = (
        direct_csa_total + utilities_total
    )

    benchmark_other_pool = (
        direct_total * others_pct
    )

    precont_other = max(
        0.0,
        (
            benchmark_other_pool
            - BENCHMARK_CONTINGENCY_RATE * direct_total
        )
        / (1.0 + BENCHMARK_CONTINGENCY_RATE),
    )

    components = inp.building_components or []

    components = [
        str(component).strip().lower()
        for component in components
    ]

    warehouse_selected = (
        str(inp.product_category or "").strip().lower()
        == "warehouse"
        or fg_type in ("Chocolate", "Bakery", "Combo")
        or any(
            "warehouse" in component
            or component.startswith("wh-")
            for component in components
        )
    )

    scope_flags = {
        "Warehouse / ASRS": warehouse_selected,

        "External / Site Development": bool(
            inp.include_roads
            or inp.include_landscaping
            or inp.include_fence
        ),

        "EPCM & Project Management": True,
        "Permits & Insurance / Statutory": True,
        "Safety & Working Dynamics": True,
    }

    active_weights = {
        key: weight
        for key, weight in OTHER_SCOPE_WEIGHTS.items()
        if scope_flags.get(key, True)
    }

    weight_total = (
        sum(active_weights.values()) or 1.0
    )

    other_rows = []
    other_total = 0.0

    for name, weight in active_weights.items():

        amount = round(
            precont_other * weight / weight_total,
            2,
        )

        if name == "External / Site Development":

            external_items = []

            if inp.include_roads:
                external_items.append({
                    "activity": "Roads, Pathways & Parking",
                    "unit": "m2",
                    "quantity": max(
                        0.0,
                        float(inp.land_area_sqm) * 0.30,
                    ),
                    "category": "Infra",
                })

            if inp.include_fence:
                external_items.append({
                    "activity": "Compound Wall / Fence",
                    "unit": "m",
                    "quantity": max(
                        0.0,
                        4 * (
                            float(inp.land_area_sqm) ** 0.5
                        ),
                    ),
                    "category": "Infra",
                })

            if inp.include_landscaping:
                external_items.append({
                    "activity": "Landscaping",
                    "unit": "m2",
                    "quantity": max(
                        0.0,
                        float(inp.land_area_sqm) * 0.15,
                    ),
                    "category": "Infra",
                })

            # Calculate after all selected external items are added.
            total_quantity = sum(
                item["quantity"]
                for item in external_items
            )

            for item in external_items:

                share = (
                    item["quantity"] / total_quantity
                    if total_quantity > 0
                    else 0
                )

                item_amount = round(
                    amount * share,
                    2,
                )

                other_rows.append({
                    **item,
                    "quantity": round(
                        item["quantity"],
                        2,
                    ),
                    "rate": (
                        round(
                            item_amount / item["quantity"],
                            2,
                        )
                        if item["quantity"] > 0
                        else 0
                    ),
                    "amount": item_amount,
                    "cost_basis": (
                        "Allocated share of existing external/site "
                        "development estimate; quantity is indicative"
                    ),
                })

            other_total += amount
            continue

        other_total += amount

        other_rows.append({
            "activity": name,
            "unit": "LS",
            "quantity": 1,
            "rate": amount,
            "amount": amount,
            "category": "Project Indirect / Scope",
            "cost_basis": (
                "Allocated share of existing non-direct project "
                "estimate; quantity is indicative"
            ),
        })

    # --------------------------------------------------
    # EMPLOYEE AND STAFF FACILITIES
    # --------------------------------------------------

    employee_facility_cost = round(
        employee_facilities.get(
            "estimated_cost",
            0,
        ),
        2,
    )

    if employee_facility_cost > 0:

        other_rows.append({
            "activity": "Employee & Staff Facilities",
            "unit": "LS",
            "quantity": 1,
            "rate": employee_facility_cost,
            "amount": employee_facility_cost,
            "category": "Employee Facilities",
            "scope": employee_facilities["items"],
            "employees": employee_facilities["employees"],
            "lockers": employee_facilities["lockers"],
            "area_sqm": employee_facilities["total_area_sqm"],
            "cost_status": (
                "Costed from country-specific employee facility rates"
            ),
        })

    for row in other_rows:
        boq_rows.append(row)

    other_total = round(
        other_total,
        2,
    )

    # --------------------------------------------------
    # CONTINGENCY AND FINAL TOTAL
    # --------------------------------------------------

    pre_contingency_subtotal = round(
        building_total
        + utilities_total
        + other_total
        + employee_facility_cost,
        2,
    )

    user_contingency_pct = max(
        0.0,
        float(
            getattr(inp, "contingency_pct", 0.0) or 0.0
        ),
    )

    contingency_pct = (
        user_contingency_pct / 100.0
    )

    contingency = round(
        pre_contingency_subtotal * contingency_pct,
        2,
    )

    total = round(
        pre_contingency_subtotal + contingency,
        2,
    )

    boq_rows.append({
        "activity": "Contingency",
        "unit": "LS",
        "quantity": 1,
        "rate": contingency,
        "amount": contingency,
        "category": "Contingency",
    })

    # --------------------------------------------------
    # EXTERNAL DEVELOPMENT TOTAL
    # --------------------------------------------------

    external_activities = {
        "Roads, Pathways & Parking",
        "Compound Wall / Fence",
        "Landscaping",
    }

    external_total = round(
        sum(
            r["amount"]
            for r in other_rows
            if r["activity"] in external_activities
        ),
        2,
    )

    # --------------------------------------------------
    # CONFIDENCE SCORE
    # --------------------------------------------------

    confidence = 88

    if not market["country_known"]:
        confidence -= 10

    if not market["city_requested"].get(
        "matched",
        False,
    ):
        confidence -= 4

    if inp.project_type != "Greenfield":
        confidence -= 5

    if inp.location_tier == "Remote":
        confidence -= 4

    if (live_index or {}).get("source") == "fallback":
        confidence -= 1

    confidence = max(
        45,
        min(96, confidence),
    )

    conf_label = (
        "High"
        if confidence >= 85
        else "Medium"
        if confidence >= 70
        else "Low"
    )

    def pct(x):
        return (
            round((x / total) * 100, 2)
            if total > 0
            else 0
        )

    def cost_per_sqm(x):
        return (
            round(x / cost_area_sqm, 2)
            if cost_area_sqm > 0
            else 0
        )

    # --------------------------------------------------
    # COST BREAKDOWN
    # --------------------------------------------------

    breakdown = [
        {
            "name": "Civil / CSA",
            "value": building_total,
            "cost_per_sqm": cost_per_sqm(building_total),
            "pct": pct(building_total),
        },
        {
            "name": "Utilities & Process",
            "value": utilities_total,
            "cost_per_sqm": cost_per_sqm(utilities_total),
            "pct": pct(utilities_total),
        },
        {
            "name": "External / Site Development",
            "value": external_total,
            "cost_per_sqm": cost_per_sqm(external_total),
            "pct": pct(external_total),
        },
        {
            "name": "EPCM & Project Management",
            "value": round(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "EPCM & Project Management"
                ),
                2,
            ),
            "cost_per_sqm": cost_per_sqm(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "EPCM & Project Management"
                )
            ),
            "pct": pct(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "EPCM & Project Management"
                )
            ),
        },
        {
            "name": "Permits & Insurance / Statutory",
            "value": round(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Permits & Insurance / Statutory"
                ),
                2,
            ),
            "cost_per_sqm": cost_per_sqm(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Permits & Insurance / Statutory"
                )
            ),
            "pct": pct(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Permits & Insurance / Statutory"
                )
            ),
        },
        {
            "name": "Safety & Working Dynamics",
            "value": round(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Safety & Working Dynamics"
                ),
                2,
            ),
            "cost_per_sqm": cost_per_sqm(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Safety & Working Dynamics"
                )
            ),
            "pct": pct(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Safety & Working Dynamics"
                )
            ),
        },
        {
            "name": "Warehouse / ASRS",
            "value": round(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Warehouse / ASRS"
                ),
                2,
            ),
            "cost_per_sqm": cost_per_sqm(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Warehouse / ASRS"
                )
            ),
            "pct": pct(
                sum(
                    r["amount"]
                    for r in other_rows
                    if r["activity"] == "Warehouse / ASRS"
                )
            ),
        },
        {
            "name": "Employee & Staff Facilities",
            "value": employee_facility_cost,
            "cost_per_sqm": cost_per_sqm(employee_facility_cost),
            "pct": pct(employee_facility_cost),
        },
        {
            "name": "Contingency",
            "value": contingency,
            "cost_per_sqm": cost_per_sqm(contingency),
            "pct": pct(contingency),
        },
    ]

    # --------------------------------------------------
    # BOQ RANKING
    # --------------------------------------------------

    sorted_boq = sorted(
        boq_rows,
        key=lambda r: r["amount"],
        reverse=True,
    )

    top12 = []

    for i, row in enumerate(
        sorted_boq[:12],
        start=1,
    ):
        r2 = dict(row)
        r2["rank"] = i
        r2["pct_of_total"] = (
            round(
                (row["amount"] / total) * 100,
                2,
            )
            if total > 0
            else 0
        )
        top12.append(r2)

    # --------------------------------------------------
    # PROJECT DURATION AND UTILITY DEMAND
    # --------------------------------------------------

    duration = round(
        8 + built_up / 6000 + (0.15 * inp.num_floors),
        1,
    )

    cap = inp.production_capacity_tpd

    is_chocolate = (
        "chocolate" in (inp.product_category or "").lower()
        or "combo" in (inp.product_category or "").lower()
    )

    is_biscuit = any(
        t in (inp.product_category or "").lower()
        for t in [
            "biscuit",
            "bakery",
            "wafer",
            "cookie",
        ]
    )

    utility_demand = {
        "water_kld": round(
            max(20, 0.30 * cap * 10),
            0,
        ),
        "steam_kg_hr": round(
            1800 if is_chocolate
            else 2200 if is_biscuit
            else max(1200, cap * 15),
            0,
        ),
        "chiller_tr": round(
            inp.cooling_tunnel_load_tr,
            0,
        ),
        "power_kva": round(
            max(500, cap * 12),
            0,
        ),
        "compressed_air_cfm": round(
            inp.compressed_air_demand_cfm,
            0,
        ),
        "etp_kld": round(
            max(30, cap * 1.2),
            0,
        ),
        "fire_water_m3": 600,
    }

    # --------------------------------------------------
    # COST TREND
    # --------------------------------------------------

    n = max(
        6,
        min(24, int(round(duration))),
    )

    trend = []

    start = datetime.now(timezone.utc)
    cum = 0.0

    for i in range(n):

        x = (i + 1) / n

        cum_pct = (
            1 / (1 + math.exp(-10 * (x - 0.5)))
        )

        period_amount = round(
            total * cum_pct - cum,
            0,
        )

        cum = total * cum_pct

        month = (
            (start.month - 1 + i) % 12 + 1
        )

        year_off = (
            (start.month - 1 + i) // 12
        )

        label = [
            "Jan", "Feb", "Mar", "Apr",
            "May", "Jun", "Jul", "Aug",
            "Sep", "Oct", "Nov", "Dec",
        ][month - 1]

        trend.append({
            "period": (
                f"{label} '{str(start.year + year_off)[-2:]}"
            ),
            "base": round(
                period_amount * 0.96,
                0,
            ),
            "current": round(
                period_amount,
                0,
            ),
            "benchmark": round(
                period_amount * 1.05,
                0,
            ),
        })

    # --------------------------------------------------
    # MARKET DELTA
    # --------------------------------------------------

    benchmark_direct = (
        USA_BASE_CSA + USA_BASE_UTIL
    )

    market_direct_psm = (
        USA_BASE_CSA * csa_factor
        + USA_BASE_UTIL * util_factor
    )

    market_delta = round(
        (
            market_direct_psm / benchmark_direct - 1.0
        ) * 100.0,
        1,
    )

    # --------------------------------------------------
    # FINAL RESPONSE
    # --------------------------------------------------

    return {
        "employee_facilities": employee_facilities,

        "totals": {
            "total_project_cost": total,
            "cost_per_sqm": (
                round(total / built_up, 2)
                if built_up
                else 0
            ),
            "cost_per_mt": (
                round(total / inp.annual_output_mt, 2)
                if inp.annual_output_mt
                else 0
            ),
            "duration_months": duration,
            "confidence_score": confidence,
            "confidence_label": conf_label,
            "contingency": contingency,
            "contingency_pct": user_contingency_pct,
            "region_benchmark_delta_pct": market_delta,
            "built_up_area_sqm": round(
                built_up,
                2,
            ),
            "employee_facility_area_sqm": round(
                employee_facilities["total_area_sqm"],
                2,
            ),
            "employee_lockers": employee_facilities["lockers"],
            "employee_seating": employee_facilities["seating"],
            "employee_shoe_storage_positions": (
                employee_facilities["street_shoe_storage_positions"]
                + employee_facilities["work_shoe_storage_positions"]
            ),
            "employee_facility_cost": employee_facility_cost,
        },

        "breakdown": breakdown,
        "employee_facilities": employee_facilities,
        "boq": sorted_boq,
        "top_cost_items": top12,
        "utilities": utility_rows,
        "utilities_total": utilities_total,
        "utility_demand": utility_demand,
        "cost_trend": trend,

        "multipliers": {
            "region": 1.0,
            "tier": round(tier_m, 4),
            "complexity": round(complexity_rel, 4),
            "building": round(structural_rel, 4),
            "utility": round(utility_environment_m, 4),
            "project_type": round(project_type_rel, 4),
            "live_material_index": round(live_m, 4),
            "floor_load": round(floor_load_m, 4),
            "floor_load_info": floor_load_info,
            "warehouse_floor_load": round(warehouse_floor_load_m, 4),
            "warehouse_floor_load_info": warehouse_floor_load_info,
            "building_components_scope": 1.0,
            "combined": round(
                floor_load_m
                * structural_rel
                * complexity_rel
                * tier_m
                * project_type_rel,
                4,
            ),
            "roof_types_by_floor": inp.roof_types_by_floor,
        },

        "market_factors": {
            "cost_method": (
                "Country benchmark basket + normalized city "
                "adjustment + product/floor-load scope drivers"
            ),
            "region": market["region"],
            "country": market["country"],
            "country_known": market["country_known"],
            "csa_factor": round(csa_factor, 4),
            "util_factor": round(util_factor, 4),
            "others_pct": round(others_pct, 4),
            "city_requested": market["city_requested"].get(
                "resolved"
            ),
            "city_benchmark": (
                market["city_benchmark"].get("resolved")
                if isinstance(
                    market["city_benchmark"],
                    dict,
                )
                else None
            ),
            "city_relative": {
                k: round(v, 4)
                for k, v in market["city_relative"].items()
            },
            "civil_effective": round(
                civil_market_m,
                4,
            ),
            "mechanical_effective": round(
                mech_market_m,
                4,
            ),
            "electrical_effective": round(
                elec_market_m,
                4,
            ),
        },

        "active_complexity": active_complexity,
        "live_rate_index": live_index or {},
    }
# ---------- AI insights ----------
async def generate_ai_insights(inp: ProjectInputs, result: Dict[str, Any]) -> Dict[str, Any]:
    """Use Claude Sonnet 4.5 to generate Key Assumptions, Risk Drivers, Optimization tips."""
    key = os.environ.get("EMERGENT_LLM_KEY")
    if not key:
        return _fallback_insights(inp, result)
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage

        session_id = f"est-{uuid.uuid4().hex[:12]}"
        system_message = (
            "You are a senior construction cost estimator for food-industry manufacturing plants. "
            "Given project inputs and computed estimate, produce concise, JSON-only response with "
            "keys: assumptions (array of 6 short bullets), risks (array of 5 short bullets), "
            "optimizations (array of 4 short bullets), executive_summary (2-3 sentence string). "
            "Return ONLY valid JSON, no markdown fences."
        )
        chat = LlmChat(api_key=key, session_id=session_id, system_message=system_message).with_model(
            "anthropic", "claude-sonnet-4-5-20250929"
        )
        payload = {
            "project": {
                "name": inp.project_name, "type": inp.project_type, "industry": inp.industry_type,
                "location": f"{inp.location_city}, {inp.location_country}", "region": inp.region,
                "tier": inp.location_tier, "capacity_tpd": inp.production_capacity_tpd,
                "annual_mt": inp.annual_output_mt, "built_up_m2": result["totals"]["built_up_area_sqm"],
                "active_complexity": result.get("active_complexity", []),
            },
            "totals_usd": result["totals"],
            "breakdown": result["breakdown"],
        }
        msg = UserMessage(text=f"Project + estimate:\n{json.dumps(payload, indent=2)}\n\nReturn JSON only.")
        text = await chat.send_message(msg)
        # Extract JSON
        m = re.search(r"{[\s\S]*}", text)
        if m:
            data = json.loads(m.group(0))
            return {
                "assumptions": data.get("assumptions", [])[:8],
                "risks": data.get("risks", [])[:8],
                "optimizations": data.get("optimizations", [])[:6],
                "executive_summary": data.get("executive_summary", ""),
                "source": "ai",
            }
    except Exception as e:
        logging.warning(f"AI insight failed: {e}")
    return _fallback_insights(inp, result)


def _fallback_insights(inp: ProjectInputs, result: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "assumptions": [
            "All dimensions in metres (m), all costs in USD",
            "Rates are inclusive of basic taxes (excl. VAT)",
            "Design basis as per applicable international and local standards",
            "Concept level quantities",
            "No night shift considered",
            "Excludes statutory approvals & financing cost",
        ],
        "risks": [
            "Utility equipment lead time",
            "Environmental compliance escalation",
            "Import duty / logistics impact",
            "Skilled labor availability",
        ],
        "optimizations": [
            "Consider PEB alternative for superstructure to reduce steel tonnage",
            "Bulk-procure utility equipment across chocolate + biscuit lines",
            "Evaluate air-cooled vs water-cooled chiller for lower CapEx",
            "Explore solar rooftop for utility power reduction (5-yr payback)",
        ],
        "executive_summary": (
            f"Concept-stage estimate for a {inp.production_capacity_tpd:.0f} TPD "
            f"{inp.industry_type.lower()} manufacturing facility in "
            f"{inp.location_city}, {inp.location_country}. "
            f"Total project cost is USD "
            f"{result['totals']['total_project_cost']:,.0f} "
            f"with {result['totals']['confidence_label'].lower()} confidence."
        ),
    }


# ---------- Routes ----------
@api_router.get("/")
async def root():
    return {"message": "Estimator API online", "version": "1.0.0"}


@api_router.get("/estimator/reference")
async def reference_data():
    """Return dropdown / static reference data for the wizard - grouped by wizard step."""
    return {
        # ---- Stage-based cost intelligence (framework) ----
        "regions": {region: list(countries.keys()) for region, countries in REGION_MULTIPLIERS.items()},        # Stage 2 - Region
        "tiers": list(LOCATION_FACTOR.keys()),              # Stage 1 - Country tier
        # ---- Step 1: Project Identification ----
        "project_types": ["Greenfield", "Brownfield / Expansion"],
        "industries": ["FMCG"],
        "product_categories": list(INDUSTRY_PRESETS.keys()),
        "product_category_load": PRODUCT_CATEGORY_LOAD,
        # ---- Step 2: Building Geometry ----
        "building_types": [
             "RCC Industrial Building", "Industrial Building (RCC + PEB)",
            "Warehouse-PEB",
        ],
        "building_components": [
            "Admin Building","RM Warehouse","Production Floor","WH-Bakery","WH-Chocolate","Utilities Block","Territory Packaging Hall","R&D Center",
        ],
        # ---- Step 3: Structural & Site ----
        "foundation_types": [
            "Isolated Footing", "Raft Foundation","Pile Foundation",
            "Engineering Fill",
        ],
        "sbc_soil_types": [
            "Hard","Soft",
        ],
        "roof_types": ["PEB + Insulated Panel", "RCC Slab", "Metal Deck + Insulation"],
        "column_types": ["RCC", "Steel", "RCC+Steel"],
        "seismic_zones": [
            "Zone 0 (Very Low)", "Zone I", "Zone II", "Zone III",
            "Zone IV", "Zone V (High)",
        ],
        "wind_zones": [
            "Zone 1 (Low)", "Zone 2", "Zone 3", "Zone 4 (High)", "Zone 5 (Cyclonic)",
        ],
        "gwt_depths": ["Shallow (<3 m)", "Medium (3-8 m)", "Deep (>8 m)"],
        # ---- Step 4: Utilities & Process ----
        "utility_scope": [
            "Boiler House", "Chiller Plant", "HVAC System", "Air Compressors",
            "WTP", "Nitrogen/CO2 Plant", "Fire Fighting System",
            "Electrical Substation", "DG Backup", "Solar Plant",
            "Steam Distribution", "Process Piping", "IT/OT System", "BMS/EMS", "WMS",
             "WWTP",
        ],
        "fuel_types": ["PNG", "LPG", "Diesel", "Biomass", "Electric"],
        "cooling_conveyor_load": ["Light", "Standard", "Heavy Duty"],
        # ---- Step 5: Infra & Site ----
        "water_availability": [
            "Municipal", "Municipal + Borewell", "Borewell", "Tanker",
            "Recycled + Fresh", "Limited",
        ],
        "grid_reliability": ["Excellent", "Good", "Average", "Poor (frequent outages)"],
        "ambient_temp_ranges": [
            "Tropical (25°C - 40°C)", "Temperate (5°C - 30°C)", "Cold (-10°C - 15°C)",
            "Hot Arid (30°C - 48°C)", "Cool Temperate (0°C - 22°C)",
        ],
        # ---- Complexity toggles ----
        "complexity": [
            {"key": "brownfield", "label": "Brownfield Tie-ins"},
            {"key": "explosion_risk", "label": "Explosion Risk / Dust Areas"},
            {"key": "utility_redundancy", "label": "Utility Redundancy (N+1)"},
            {"key": "remote_site", "label": "Remote Site"},
        ],
        "currencies": list(CURRENCY_SYMBOLS.keys()),
        "cities": sorted({k.title() for k in CITY_FACTORS.keys()}),
    }


@api_router.get("/estimator/rate-index")
async def rate_index():
    """Live construction material cost index (copper price proxy)."""
    return await get_live_rate_index()


@api_router.post("/estimator/insights")
async def insights(payload: Dict[str, Any]):
    """Return only AI insights for given inputs + result. Runs in parallel with
    the fast calculate path so KPIs update instantly."""
    inp_data = payload.get("inputs") or {}
    result = payload.get("result") or {}
    inp = ProjectInputs(**inp_data)
    ai = await generate_ai_insights(inp, result)
    return ai


@api_router.post("/estimator/calculate")
async def calculate(inp: ProjectInputs):
    live_index = await get_live_rate_index()
    result = compute_estimate(inp, live_index=live_index)
    ai = await generate_ai_insights(inp, result)
    result["insights"] = ai
    return result


@api_router.post("/estimator/calculate-fast")
async def calculate_fast(inp: ProjectInputs):
    """Fast estimate endpoint for live dashboard calculations."""

    try:
        live_index = await get_live_rate_index()

        result = compute_estimate(
            inp,
            live_index=live_index,
        )

        return result

    except Exception as e:
        import traceback

        print("ERROR IN calculate-fast:")
        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail=f"Estimator calculation failed: {str(e)}",
        )


@api_router.post("/estimator/save")
async def save_estimate(payload: Dict[str, Any]):
    inputs = payload.get("inputs")
    result = payload.get("result")

    if not inputs or not result:
        raise HTTPException(400, "inputs and result required")

    estimate_count = await db.estimates.count_documents({})

    if estimate_count >= 50:
        raise HTTPException(
            status_code=409,
            detail="You have reached the limit of 50 saved estimates. Please delete an estimate before saving another."
        )

    est = Estimate(inputs=inputs, result=result)
    doc = est.model_dump()

    await db.estimates.insert_one(doc)

    return {"id": est.id, "created_at": est.created_at}


@api_router.get("/estimator/list")
async def list_estimates():
    docs = await db.estimates.find(
        {},
        {"_id": 0}
    ).sort("created_at", -1).to_list(50)

    return [
        {
            "id": d["id"],
            "created_at": d["created_at"],
            "project_name": d["inputs"].get("project_name", "Unnamed"),
            "city": d["inputs"].get("location_city", ""),
            "country": d["inputs"].get("location_country", ""),
            "total": d["result"]["totals"]["total_project_cost"],
        }
        for d in docs
    ]



@api_router.get("/estimator/location-lookup")
async def location_lookup(city: str):
    city = city.strip()

    if not city:
        raise HTTPException(
            status_code=400,
            detail="Please enter a city name."
        )

    try:
        locations = await lookup_city_location(city)

        if not locations:
            raise HTTPException(
                status_code=404,
                detail=f"No matching city found for '{city}'."
            )

        return {"locations": locations}

    except HTTPException:
        raise

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="Location search timed out. Please try again."
        )

    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Could not connect to the location service."
        )

    except Exception:
        logging.exception("Location lookup failed")
        raise HTTPException(
            status_code=500,
            detail="Location lookup failed. Please try again."
        )



@api_router.get("/estimator/{est_id}")
async def get_saved_estimate(est_id: str):
    estimate = await db.estimates.find_one(
        {"id": est_id},
        {"_id": 0}
    )

    if not estimate:
        raise HTTPException(404, "Estimate not found")

    return estimate

@api_router.delete("/estimator/{est_id}")
async def delete_saved_estimate(est_id: str):
    result = await db.estimates.delete_one({"id": est_id})

    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Estimate not found")

    return {"deleted": True, "id": est_id}


app.include_router(api_router)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()

app = CORSMiddleware(
    app=app,
    allow_origins=[
        "http://localhost:3000",
        "https://constructionestimator.vercel.app",
        "https://constructionestimator-virid.vercel.app",
    ],
    allow_origin_regex=(
        r"^https://constructionestimator-[a-z0-9-]+-"
        r"divijaakunuri\.vercel\.app$"
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)