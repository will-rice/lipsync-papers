import os
from pathlib import Path

import pytest

from papers_pipeline.config import load_config
from papers_pipeline.models import Paper
from papers_pipeline.topics import TopicDecision, build_topic_gate

CONFIG_PATH = Path(__file__).resolve().parents[1] / "papers.yml"
MISSING_RELEVANCE = TopicDecision(False, "missing included term")


@pytest.mark.parametrize(
    ("title", "abstract", "expected"),
    [
        (
            "Audio-Driven Talking Face Generation",
            "We propose a diffusion model for lip sync.",
            TopicDecision(True, "accepted"),
        ),
        (
            "Neural Dubbing for Film",
            "Visual dubbing with a transformer.",
            TopicDecision(True, "accepted"),
        ),
        (
            "Neural Speech Enhancement",
            "A deep learning model for denoising.",
            MISSING_RELEVANCE,
        ),
        (
            "Lip Reading Sentences in the Wild",
            "We train a visual speech recognition model on talking faces.",
            TopicDecision(True, "accepted"),
        ),
        (
            "Streaming Transformer Transducer Based Speech Recognition",
            "This paper applies talking-head attention to dictation.",
            TopicDecision(False, "matched excluded term: talking-head attention"),
        ),
        (
            "VOODOO 3D: One-Shot 3D Head Reenactment",
            "A volumetric disentanglement of source appearance and driver expressions.",
            TopicDecision(True, "accepted"),
        ),
        (
            "AURA: AUdio-dRiven streaming Avatar",
            (
                "Current audio-driven video diffusion models can synthesize "
                "realistic talking-head videos."
            ),
            TopicDecision(True, "accepted"),
        ),
        (
            "Lip-Sync Error Detection",
            "A transformer scores audio-visual offsets.",
            TopicDecision(True, "accepted"),
        ),
        (
            "Talking-Face Generation",
            "A diffusion model.",
            TopicDecision(True, "accepted"),
        ),
        (
            "Lip Syncing Talking Heads",
            "A neural renderer.",
            TopicDecision(True, "accepted"),
        ),
        (
            "Talking Head Editing",
            "We edit StyleGAN2 latents and compare with FSGANv2 and GANs.",
            TopicDecision(True, "accepted"),
        ),
        (
            "ScanTalk: 3D Talking Heads from Unregistered Scans",
            "Our approach relies on the DiffusionNet architecture.",
            TopicDecision(True, "accepted"),
        ),
        (
            (
                "AUHead: Realistic Emotional Talking Head Generation via Action "
                "Units Control"
            ),
            (
                "We leverage the generation abilities of large audio-language "
                "models (ALMs) and propose an AU-driven controllable diffusion model."
            ),
            TopicDecision(True, "accepted"),
        ),
        (
            (
                "Audio Language Model for Deepfake Detection Grounded in Acoustic "
                "Chain-of-Thought"
            ),
            "Deepfake speech detection systems with a multimodal reasoning model.",
            MISSING_RELEVANCE,
        ),
        (
            "Wav2Lip Revisited",
            "A diffusion model.",
            TopicDecision(True, "accepted"),
        ),
        (
            "Expressive Portrait Animation",
            "A video diffusion transformer.",
            TopicDecision(True, "accepted"),
        ),
        (
            "Audio-Driven Avatar Video Generation",
            "A diffusion model.",
            TopicDecision(True, "accepted"),
        ),
        (
            "Co-Speech Gesture Generation",
            "A diffusion model.",
            MISSING_RELEVANCE,
        ),
        (
            "Geometry-Aware 3D Head Synthesis",
            "A GAN for 360 degree heads.",
            MISSING_RELEVANCE,
        ),
        (
            "MakeItTalk: Speaker-Aware Talking-Head Animation",
            (
                "We present a method that generates expressive talking heads from a "
                "single facial image with audio as the only input."
            ),
            TopicDecision(True, "accepted"),
        ),
        (
            "PersonaTalk: Bring Attention to Your Persona in Visual Dubbing",
            (
                "An attention-based two-stage framework, including geometry "
                "construction and face rendering."
            ),
            TopicDecision(True, "accepted"),
        ),
        (
            (
                "CineDub: Scaling End-to-End Video Dubbing to Multi-Speaker Dialogues "
                "with Coherent Sound Effects"
            ),
            "Automatic video dubbing in the wild remains fundamentally limited.",
            TopicDecision(True, "accepted"),
        ),
        (
            (
                "Real-time Neural Radiance Talking Portrait Synthesis via "
                "Audio-spatial Decomposition"
            ),
            "Dynamic Neural Radiance Fields (NeRF) model talking portraits.",
            TopicDecision(True, "accepted"),
        ),
        (
            (
                "Alignment-Free Text-Audiobox for Voice Dubbing and Full-Duplex "
                "Dialogue Synthesis"
            ),
            "A unified framework for high-quality voice dubbing.",
            MISSING_RELEVANCE,
        ),
    ],
)
def test_configured_topic_gate_applies_repository_terms(
    paper: Paper, title: str, abstract: str, expected: TopicDecision
) -> None:
    config = load_config(CONFIG_PATH, os.environ)
    gate = build_topic_gate(config.topic)

    decision = gate(paper.model_copy(update={"title": title, "abstract": abstract}))

    assert decision.accepted == expected.accepted
    assert decision.reason.startswith(expected.reason)
