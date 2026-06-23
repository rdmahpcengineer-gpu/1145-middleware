"""CI guard: the SE-1 seam is version-pinned. If alchemist-contracts resolves to
anything but the pinned 0.1.0, fail loudly — that is contract drift, and the
middleware<->backend SE-1 wire is only guaranteed to decode at a shared version.
"""

import importlib.metadata as metadata


def test_alchemist_contracts_pinned_to_seam_version():
    assert metadata.version("alchemist-contracts") == "0.1.0"


def test_se1_wire_types_import_from_contract():
    # The boundary types are imported, never hand-declared.
    from alchemist_contracts import se1, se1_grpc

    assert se1.Utterance.DESCRIPTOR.full_name == "alchemist.v0.Utterance"
    assert hasattr(se1_grpc, "Se1BridgeStub")
