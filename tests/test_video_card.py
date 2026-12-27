"""Glint is not advised where there is no video card."""
import pytest

from app.core import video_card


@pytest.mark.parametrize("identifiers, real", [
    ([r"PCI\VEN_1002&DEV_73EF&SUBSYS_00000000"], True), ([r"pci\ven_10de&dev_2684"], True), ([r"PCI\VEN_8086&DEV_A780"], True),
    ([r"VMBUS\{da0a7802-e377-4aac-8e77-0558eb1073f8}"], False), ([r"PCI\VEN_15AD&DEV_0405"], False), ([r"ROOT\BasicDisplay"], False),
    ([r"VMBUS\{da0a7802}", r"PCI\VEN_10DE&DEV_1EB8"], True)])
def test_only_real_makers_count(identifiers, real):
    assert video_card.is_real(identifiers) is real


@pytest.mark.parametrize("attached, installed, answer", [([], [], True), ([r"VMBUS\{x}"], [], False), ([r"VMBUS\{x}"], [r"pci\ven_8086&dev_1"], True)])
def test_no_warning_in_doubt(monkeypatch, attached, installed, answer):
    monkeypatch.setattr(video_card.sys, "platform", "win32")
    monkeypatch.setattr(video_card, "_attached", lambda: attached)
    monkeypatch.setattr(video_card, "_installed", lambda: installed)
    video_card.has_video_card.cache_clear()
    try:
        assert video_card.has_video_card() is answer
    finally:
        video_card.has_video_card.cache_clear()
