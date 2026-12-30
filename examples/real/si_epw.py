"""Prepare the optional Si full k grid and a draft EPW request. No solver calls."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from examples.real import si_qe
from tools.teflow import config, prepare
from tools.teflow.examples import model


def draft():
    # This is a diagnostic choice for the fixed Si example. Re-check the actual eigenvalues.
    card = model("epw-coarse")
    card.update(prefix="si", assets={})
    card["groups"]["inputepw"].update(
        nk1=4, nk2=4, nk3=4, nq1=2, nq2=2, nq3=2, nkf1=4, nkf2=4, nkf3=4,
        nqf1=2, nqf2=2, nqf3=2, nbndsub=8, dis_win_max=17., dis_froz_max=8.,
        dis_froz_min=-6., dvscf_dir="./save/", asr_typ="crystal", lpolar=False, num_iter=120,
        **{"proj(1)": "Si:sp3", "wdata(1)": "dis_num_iter = 400", "wdata(2)": "guiding_centres = .true."})
    return card


def create(profile):
    p = si_qe.profile(profile)
    root = p["run_root"]
    source = si_qe.checked(root, si_qe.SWEEP[-1])
    si_qe.checked(root, "phonons")
    request = root / "epw-request.json"
    if request.exists() or request.is_symlink():
        raise ValueError("keep the existing request and check your previous attempt")
    card = si_qe.scf(si_qe.LEVELS[-1])
    card.update(stage="epw-nscf", origin="positive")
    del card["offset"]
    card["groups"]["system"]["nbnd"] = 12
    full = prepare.bind(card, source, trees=["out/si.save"])
    prepare.prepare(full, p, "epw-nscf", source)
    config.write_json(request, draft())
    print("Prepared epw-nscf and epw-request.json. Check the projections and windows. No EPW run.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--config", type=Path, required=True)
    try:
        create(parser.parse_args().config)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.error(str(exc))
