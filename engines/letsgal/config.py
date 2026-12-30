"""Configuration for LetsGal Studio chapter and code output."""

from dataclasses import dataclass

from core.config_manager import EngineConfig


@dataclass
class LetsGalConfig(EngineConfig):
    """Native chapters use resources.project_root as the read-only Studio project."""

    engine_type: str = "letsgal"
    file_extension: str = ".json"
    output_format: str = "json"
    indent_size: int = 0
    use_macro: bool = False

    default_transition: str = ""
    default_transition_duration: str = ""
    default_transition_wait: bool = False

    music_loop: bool = True
    ambience_loop: bool = True
    sound_loop: bool = False

    def __post_init__(self):
        if self.output_format not in ("json", "text"):
            raise ValueError("LetsGal output_format 仅支持 json 或 text")
        self.file_extension = ".json" if self.output_format == "json" else ".txt"

    @property
    def keep_default_na(self):
        return self.output_format != "json"

    @property
    def batch_exporter(self):
        if self.output_format == "json":
            from .chapter_builder import export_chapters
            return export_chapters
        return None

    @property
    def range_exporter(self):
        if self.output_format == "json":
            from .chapter_builder import export_range
            return export_range
        return None
