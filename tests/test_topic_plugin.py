import os
from pathlib import Path

import pytest

from papers_pipeline.config import load_config
from papers_pipeline.models import Paper
from papers_pipeline.topics import TopicDecision, build_topic_gate

CONFIG_PATH = Path(__file__).resolve().parents[1] / "papers.yml"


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
            "Lip Sync in Live Theatre",
            "A study of actors and audiences.",
            TopicDecision(False, "missing ML keyword"),
        ),
        (
            "Neural Speech Enhancement",
            "A deep learning model for denoising.",
            TopicDecision(False, "missing lipsync relevance keyword"),
        ),
        (
            "Talking Head Generation for Speech Recognition",
            "A neural talking face model.",
            TopicDecision(False, "matched excluded term: speech recognition"),
        ),
        (
            "AURA: AUdio-dRiven streaming Avatar",
            "Current audio-driven video diffusion models can synthesize "
            "realistic talking-head videos.",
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
            "Lip Sync in Live Theatre",
            "An organized study of actors and their organs of speech.",
            TopicDecision(False, "missing ML keyword"),
        ),
        (
            "Lip Sync Watermarks",
            "Steganography hides an elegant mark in the doppelgangers.",
            TopicDecision(False, "missing ML keyword"),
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
            "AUHead: Realistic Emotional Talking Head Generation via Action "
            "Units Control",
            "We leverage the generation abilities of large audio-language "
            "models (ALMs) and propose an AU-driven controllable diffusion model.",
            TopicDecision(True, "accepted"),
        ),
        (
            "Audio Language Model for Deepfake Detection Grounded in Acoustic "
            "Chain-of-Thought",
            "Deepfake speech detection systems with a multimodal reasoning model.",
            TopicDecision(False, "missing lipsync relevance keyword"),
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
            TopicDecision(False, "missing lipsync relevance keyword"),
        ),
        (
            "Geometry-Aware 3D Head Synthesis",
            "A GAN for 360 degree heads.",
            TopicDecision(False, "missing lipsync relevance keyword"),
        ),
    ],
)
def test_configured_topic_plugin_applies_legacy_rules(
    paper: Paper, title: str, abstract: str, expected: TopicDecision
) -> None:
    config = load_config(CONFIG_PATH, os.environ)
    gate = build_topic_gate(config.topic)

    decision = gate(paper.model_copy(update={"title": title, "abstract": abstract}))

    assert config.topic.plugin == "topic_plugin:accept_topic"
    assert decision == expected
