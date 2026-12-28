"""LetsGal Studio 4 chapter engine."""

from typing import List, Optional

from core.engine_processor import EngineProcessor
from core.engine_registry import register_engine

from .config import LetsGalConfig


@register_engine(
    name="letsgal",
    display_name="LetsGal Studio",
    file_extension=".json",
    config_class=LetsGalConfig,
    description="LetsGal Studio 4 原生章节 JSON，兼容代码视图 TXT",
)
def create_letsgal_processor(
    config: LetsGalConfig,
    translator,
    generator_categories: Optional[List[str]] = None,
):
    """Create a processor for native chapters or code view."""
    processor = EngineProcessor(
        "letsgal",
        translator,
        config,
        generator_categories or [],
    )
    processor.setup()
    return processor


__all__ = ["LetsGalConfig", "create_letsgal_processor"]
