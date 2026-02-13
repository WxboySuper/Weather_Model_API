"""Input validation for weather API endpoints.

Provides Pydantic models and validators for all endpoint parameters.
Critical for AI agents to receive proper error messages when making invalid requests.
"""
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Literal
from fastapi import HTTPException


# Valid model names
VALID_MODELS = ["HRRR", "RAP", "GFS", "NAM", "GEFS"]

# Model-specific forecast hour limits
MODEL_LIMITS = {
    "HRRR": 48,
    "RAP": 21,
    "GFS": 384,
    "NAM": 84,
    "GEFS": 384
}


class LocationParams(BaseModel):
    """Validated latitude/longitude parameters."""
    lat: float = Field(..., ge=-90, le=90, description="Latitude in degrees (-90 to 90)")
    lon: float = Field(..., ge=-180, le=180, description="Longitude in degrees (-180 to 180)")


class ForecastParams(BaseModel):
    """Validated forecast request parameters."""
    lat: float = Field(..., ge=-90, le=90, description="Latitude in degrees (-90 to 90)")
    lon: float = Field(..., ge=-180, le=180, description="Longitude in degrees (-180 to 180)")
    model: Optional[str] = Field(None, description="Model name (HRRR, RAP, GFS, NAM, GEFS)")
    cycle: Optional[str] = Field(None, pattern=r"^\d{2}Z$", description="Model cycle (e.g., 00Z, 12Z)")
    f_hour: Optional[int] = Field(None, ge=0, le=384, description="Forecast hour (0-384)")
    units: str = Field("imperial", pattern="^(imperial|metric)$")
    
    @field_validator("model")
    @classmethod
    def validate_model(cls, v):
        if v is not None and v.upper() not in VALID_MODELS:
            raise ValueError(f"Model must be one of: {', '.join(VALID_MODELS)}")
        return v.upper() if v else None
    
    @field_validator("f_hour")
    @classmethod
    def validate_f_hour(cls, v, info):
        """Validate forecast hour is within model limits."""
        if v is not None:
            # Get model from values if available
            model = info.data.get('model')
            if model and model.upper() in MODEL_LIMITS:
                max_hour = MODEL_LIMITS[model.upper()]
                if v > max_hour:
                    raise ValueError(f"{model} forecast hours limited to 0-{max_hour}")
        return v


class TimeSeriesParams(BaseModel):
    """Validated time series request parameters."""
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)
    model: str = Field("GFS", description="Model name")
    cycle: Optional[str] = Field(None, pattern=r"^\d{2}Z$")
    start_hour: int = Field(0, ge=0, le=384)
    end_hour: int = Field(48, ge=0, le=384)
    interval: int = Field(3, ge=1, le=24, description="Hours between data points")
    units: str = Field("imperial", pattern="^(imperial|metric)$")
    
    @field_validator("model")
    @classmethod
    def validate_model(cls, v):
        if v.upper() not in VALID_MODELS:
            raise ValueError(f"Model must be one of: {', '.join(VALID_MODELS)}")
        return v.upper()
    
    @field_validator("end_hour")
    @classmethod
    def validate_end_after_start(cls, v, info):
        start = info.data.get('start_hour', 0)
        if v <= start:
            raise ValueError(f"end_hour ({v}) must be greater than start_hour ({start})")
        return v


class BatchLocation(BaseModel):
    """Single location in batch request."""
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)
    label: Optional[str] = Field(None, max_length=100, description="Human-readable label")


class BatchParams(BaseModel):
    """Validated batch forecast request."""
    locations: List[BatchLocation] = Field(..., min_length=1, max_length=50, 
                                           description="1-50 locations to query")
    model: Optional[str] = Field(None)
    f_hour: Optional[int] = Field(None, ge=0, le=384)
    
    @field_validator("model")
    @classmethod
    def validate_model(cls, v):
        if v is not None and v.upper() not in VALID_MODELS:
            raise ValueError(f"Model must be one of: {', '.join(VALID_MODELS)}")
        return v.upper() if v else None


class ScanParams(BaseModel):
    """Validated synoptic pattern scan parameters."""
    model: str = Field("GFS", description="Model for scan")
    cycle: Optional[str] = Field(None, pattern=r"^\d{2}Z$")
    f_hour: int = Field(0, ge=0, le=384, description="Forecast hour to scan")
    
    @field_validator("model")
    @classmethod
    def validate_model(cls, v):
        if v.upper() not in VALID_MODELS:
            raise ValueError(f"Model must be one of: {', '.join(VALID_MODELS)}")
        return v.upper()


class AnalysisParams(BaseModel):
    """Validated meteorological analysis parameters."""
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)
    model: Optional[str] = Field(None)
    cycle: Optional[str] = Field(None, pattern=r"^\d{2}Z$")
    f_hour: Optional[int] = Field(None, ge=0, le=384)
    
    @field_validator("model")
    @classmethod
    def validate_model(cls, v):
        if v is not None and v.upper() not in VALID_MODELS:
            raise ValueError(f"Model must be one of: {', '.join(VALID_MODELS)}")
        return v.upper() if v else None


def validate_request(params_class, **kwargs):
    """Helper to validate request parameters and return validated model.
    
    Raises HTTPException with proper error details if validation fails.
    """
    try:
        return params_class(**kwargs)
    except Exception as e:
        # Convert Pydantic validation errors to HTTPException
        raise HTTPException(
            status_code=422,
            detail={
                "error": "validation_error",
                "message": str(e),
                "ai_hint": "Check parameter ranges and format. Valid models: HRRR, RAP, GFS, NAM, GEFS. "
                          "Lat: -90 to 90, Lon: -180 to 180, Cycle: 00Z format."
            }
        )
