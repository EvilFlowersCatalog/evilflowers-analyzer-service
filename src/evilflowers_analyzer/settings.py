"""The analyzer's configuration: the kit's ``WorkerSettings`` plus the queues it sends to and the layout pass.

Every field keeps the environment variable name the deployments already set (``REDIS_URL``, ``ANALYZER_QUEUE``,
``CATALOG_API_KEY``, ``LAYOUT_BATCH_PAGES``, ``EXTRACT_MAX_PASSES`` …).

Docling's model cache is not a setting here: the Hugging Face libraries read ``HF_HOME`` (``/models`` in the image,
a volume) themselves.
"""

from functools import lru_cache

from pydantic import AliasChoices, Field

from evilflowers_worker.judges import Judges, JudgeSettings
from evilflowers_worker.settings import WorkerSettings


class Settings(WorkerSettings, JudgeSettings):
    """``JudgeSettings`` (``DECIDER_ENABLED``, ``DECIDER_URL``, ``JUDGE_*``): the decider asked about detected headings
    (#9, ``outline.SECTION_HEADING``). Off or without ``DECIDER_URL``, the outline is detected as before."""

    # -- What it consumes -------------------------------------------------------------------------------------------
    #: The queue of `evilflowers_analyzer.extract` (#10, knowledge#14: ``evilflowers.<service>``). Tasks routed by
    #: this app (a requeued extract) go here.
    queue: str = Field("evilflowers.analyzer", validation_alias=AliasChoices("ANALYZER_QUEUE", "QUEUE"))
    #: The pre-#10 queue, consumed next to ``queue`` while a catalog that still sends to it drains (knowledge#14
    #: rollout step 1). Empty (``ANALYZER_LEGACY_QUEUE=``) consumes ``queue`` only; the default goes in step 3, once
    #: the list stays empty (#11).
    legacy_queue: str = Field("evilflowers_analyzer", validation_alias=AliasChoices("ANALYZER_LEGACY_QUEUE"))
    #: 15 min lets a typical book (3-10 min) finish on scale-in; only long ones are cut and requeued. Must stay under
    #: the pod's termination grace.
    worker_soft_shutdown_timeout: float = Field(900.0, ge=0)
    #: Passes of one run's `extract` before the run is failed instead of started again (#3). A pass is a delivery of
    #: the same message: the worker died (OOM) or was stopped during the one before.
    max_deliveries: int = Field(5, ge=0, validation_alias=AliasChoices("EXTRACT_MAX_PASSES", "MAX_DELIVERIES"))

    # -- Standalone (#8): the books digitalizer's layout task, no catalog -------------------------------------------
    #: Consume the standalone queues instead of ``ANALYZER_QUEUE``: the digitalizer's own Deployment of the same
    #: image (Redis db 8 through ``REDIS_URL``; it needs no ``CATALOG_API_KEY``).
    standalone: bool = Field(False, validation_alias=AliasChoices("ANALYZER_STANDALONE", "STANDALONE"))
    #: Bulk jobs, up to 32 leaves each.
    standalone_queue: str = "evilflowers_analyzer.standalone"
    #: One leaf an operator is waiting for.
    standalone_interactive_queue: str = "evilflowers_analyzer.standalone.interactive"

    # -- Queues of the services the analyzer sends jobs to ------------------------------------------------------------
    #: Each text job has its own queue (#4, evilflowers-text-service#13). The old shared ``TEXT_QUEUE`` is
    #: deliberately not read: a manifest still setting it to ``evilflowers_text_worker`` would silently keep both on
    #: the legacy queue.
    text_tables_queue: str = "evilflowers.text.tables"
    text_paragraphs_queue: str = "evilflowers.text.paragraphs"
    #: #10. A deployment whose image / equation workers do not consume the new names yet (prod until
    #: image-service#8 and equation-service#10 ship) sets ``IMAGE_QUEUE=evilflowers_image`` /
    #: ``EQUATION_QUEUE=evilflowers_equation``.
    image_queue: str = "evilflowers.image"
    equation_queue: str = "evilflowers.equation"

    # -- Layout (Docling) -----------------------------------------------------------------------------------------
    #: Pages per Docling conversion; bounds memory on long books.
    layout_batch_pages: int = Field(16, ge=1)
    #: Docling's CPU threads; must equal the pod's CPU limit (knowledge Known-Issues 45).
    layout_threads: int = Field(4, ge=1)
    #: Send figures, equations and tables per layout batch, each its own job (``equations:0001-0008``), as soon as the
    #: batch is laid out, instead of once per book after the whole pass (#2). Needs services that report under the
    #: ``job`` kwarg (text#16, image#5); until they all do, keep it off.
    dispatch_per_batch: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_judges() -> Judges:
    """The process's judge clients: their circuit breakers outlive one run."""
    return Judges.from_settings(get_settings())
