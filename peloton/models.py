from __future__ import annotations

from pydantic import BaseModel

from typing import Any, Dict, List, Optional

class PelotonUser(BaseModel):
    id: Optional[str] = None
    username: Optional[str] = None
    email: Optional[str] = None
    
class HeartRateZoneDurations(BaseModel):
    heart_rate_z1_duration: Optional[int] = None
    heart_rate_z2_duration: Optional[int] = None
    heart_rate_z3_duration: Optional[int] = None
    heart_rate_z4_duration: Optional[int] = None
    heart_rate_z5_duration: Optional[int] = None


class EffortZones(BaseModel):
    total_effort_points: Optional[float] = None
    heart_rate_zone_durations: Optional[HeartRateZoneDurations] = None

class Offsets(BaseModel):
    start: Optional[int] = None
    end: Optional[int] = None


class Metric2(BaseModel):
    name: Optional[str] = None
    upper: Optional[int] = None
    lower: Optional[int] = None

class TargetMetric(BaseModel):
    offsets: Optional[Offsets] = None
    segment_type: Optional[str] = None
    metrics: Optional[List[Metric2]] = None


class TimeInMetricItem(BaseModel):
    name: Optional[str] = None
    value: Optional[int] = None
    distribution: Optional[Dict[str, int]] = None


class TargetMetricsPerformanceData(BaseModel):
    target_metrics: Optional[List[TargetMetric]] = None
    time_in_metric: Optional[List[TimeInMetricItem]] = None

class MuscleGroupScoreItem(BaseModel):
    muscle_group: Optional[str] = None
    score: Optional[float] = None
    percentage: Optional[int] = None
    bucket: Optional[int] = None
    display_name: Optional[str] = None

class HeaderItem(BaseModel):
    slug: Optional[str] = None
    display_name: Optional[str] = None


class Datum(BaseModel):
    slug: Optional[str] = None
    value: Optional[float] = None
    unit: Optional[str] = None


class Metric1(BaseModel):
    is_best: Optional[bool] = None
    has_floor_segment: Optional[bool] = None
    data: Optional[List[Datum]] = None


class SplitsMetrics(BaseModel):
    header: Optional[List[HeaderItem]] = None
    metrics: Optional[List[Metric1]] = None

class Split(BaseModel):
    distance_marker: Optional[float] = None
    order: Optional[int] = None
    seconds: Optional[float] = None
    elevation_change: Optional[Any] = None
    has_floor_segment: Optional[bool] = None
    is_best: Optional[bool] = None

class SplitsData(BaseModel):
    distance_marker_display_unit: Optional[str] = None
    elevation_change_display_unit: Optional[str] = None
    splits: Optional[List[Split]] = None


class Zone(BaseModel):
    display_name: Optional[str] = None
    slug: Optional[str] = None
    range: Optional[str] = None
    duration: Optional[int] = None
    max_value: Optional[int] = None
    min_value: Optional[int] = None


class Metric(BaseModel):
    display_name: Optional[str] = None
    display_unit: Optional[str] = None
    max_value: Optional[float] = None
    average_value: Optional[float] = None
    values: Optional[List[float]] = None
    slug: Optional[str] = None
    zones: Optional[List[Zone]] = None
    missing_data_duration: Optional[int] = None

class AverageSummary(BaseModel):
    display_name: Optional[str] = None
    display_unit: Optional[str] = None
    value: Optional[float] = None
    slug: Optional[str] = None


class Summary(BaseModel):
    display_name: Optional[str] = None
    display_unit: Optional[str] = None
    value: Optional[float] = None
    slug: Optional[str] = None

class SegmentListItem(BaseModel):
    id: Optional[str] = None
    length: Optional[int] = None
    start_time_offset: Optional[int] = None
    icon_url: Optional[str] = None
    intensity_in_mets: Optional[float] = None
    metrics_type: Optional[str] = None
    icon_name: Optional[str] = None
    icon_slug: Optional[str] = None
    name: Optional[str] = None
    is_drill: Optional[bool] = None

class GraphData(BaseModel):
    upper: Optional[List[int]] = None
    lower: Optional[List[int]] = None
    average: Optional[List[int]] = None


class TargetGraphMetric(BaseModel):
    graph_data: Optional[GraphData] = None
    max: Optional[int] = None
    min: Optional[int] = None
    average: Optional[int] = None
    type: Optional[str] = None


class TargetPerformanceMetrics(BaseModel):
    target_graph_metrics: Optional[List[TargetGraphMetric]] = None
    cadence_time_in_range: Optional[int] = None
    resistance_time_in_range: Optional[int] = None
    
class PerformanceData(BaseModel):
    duration: Optional[int] = None
    is_class_plan_shown: Optional[bool] = None
    segment_list: Optional[List[SegmentListItem]] = None
    seconds_since_pedaling_start: Optional[List[int]] = None
    average_summaries: Optional[List[AverageSummary]] = None
    summaries: Optional[List[Summary]] = None
    metrics: Optional[List[Metric]] = None
    has_apple_watch_metrics: Optional[bool] = None
    location_data: Optional[List] = None
    is_location_data_accurate: Optional[Any] = None
    splits_data: Optional[SplitsData] = None
    splits_metrics: Optional[SplitsMetrics] = None
    target_performance_metrics: Optional[TargetPerformanceMetrics] = None
    target_metrics_compliance: Optional[Dict[str, Any]] = None
    target_metrics_performance_data: Optional[TargetMetricsPerformanceData] = None
    effort_zones: Optional[EffortZones] = None
    muscle_group_score: Optional[List[MuscleGroupScoreItem]] = None
