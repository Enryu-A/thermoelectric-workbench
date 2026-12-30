"""Synthetic parameter examples. Never include real potentials or solver outputs."""
import json
from .._inputs import ROOT, STAGES

DIGEST = "0" * 64


def example(name):
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


def model(stage):
    exe = STAGES[stage]["exe"]
    if exe == "vasp_std":
        c = example("vasp-scf.json")
        c["stage"] = stage
        if STAGES[stage]["fixed"].get("ICHARG") == 11:
            c["assets"]["CHGCAR"] = DIGEST
        for key in STAGES[stage]["required"]:
            c["tags"].setdefault(key, {"PREC": "Accurate", "NSW": 10, "NEDOS": 501, "LORBIT": 11,
                                       "ISIF": 3, "NFREE": 2, "IBRION": 2, "EDIFFG": -0.01}.get(key, 1))
        return c
    if stage == "shengbte":
        groups = {
            "allocations": {"nelements": 1, "natoms": 1, "ngrid(:)": [2, 2, 2]},
            "crystal": {"lfactor": 0.1, "scell(:)": [2, 2, 2], "elements": ["X"], "types": [1],
                        "lattvec(:,1)": [4, 0, 0], "lattvec(:,2)": [0, 4, 0], "lattvec(:,3)": [0, 0, 4],
                        "positions(:,1)": [0, 0, 0]},
            "parameters": {"t": 300, "scalebroad": 1},
            "flags": {"nonanalytic": False, "convergence": True},
        }
        return dict(stage=stage, groups=groups, assets={"FORCE_CONSTANTS_2ND": DIGEST, "FORCE_CONSTANTS_3RD": DIGEST})
    c = example("scf.json")
    c["stage"] = stage
    upstream = {
        "bands": 2, "nscf": 2, "epw-nscf": 2, "ph": 3, "projwfc": 3, "epw-coarse": 3,
        "bands-pp": 3, "dos": 2,
    }
    for name in ["data-file-schema.xml", "charge-density.dat", "wfc1.dat"][:upstream.get(stage, 0)]:
        c["assets"]["out/demo.save/" + name] = DIGEST
    if exe == "pw.x":
        if stage.endswith("relax"):
            c["groups"]["ions"] = {"ion_dynamics": "bfgs"}
            c["groups"]["control"]["forc_conv_thr"] = 1e-4
            if stage == "vc-relax":
                c["groups"]["cell"] = {"cell_dynamics": "bfgs"}
        if stage in {"bands", "nscf", "epw-nscf"}:
            c["groups"]["system"]["nbnd"] = 8
        if stage == "bands":
            del c["mesh"], c["offset"]
            c["path"] = [[0, 0, 0, 10], [0.5, 0, 0, 1]]
        if stage == "epw-nscf":
            del c["offset"]
            c["origin"] = "positive"
        return c
    result = dict(stage=stage, assets={k: v for k, v in c["assets"].items() if k.startswith("out/")})
    if stage not in {"matdyn", "q2r"}:
        result["prefix"] = "demo"
    if exe == "epw.x":
        epw = dict(nbndsub=4, dvscf_dir="./save", nk1=2, nk2=2, nk3=2, nq1=2, nq2=2, nq3=2)
        if stage == "epw-coarse":
            epw.update({"proj(1)": "X:s", "dis_win_max": 6, "dis_froz_max": 4})
            result["assets"]["save/demo.dvscf_q1"] = DIGEST
        else:
            result["assets"].update({"out/demo.epmatwp1": DIGEST, "demo.ukk": DIGEST})
            epw.update(nkf1=8, nkf2=8, nkf3=8, nqf1=8, nqf2=8, nqf3=8,
                       ncarrier=1e17, nstemp=1, temps=[300], fsthick=0.5, degaussw=0.01)
            if stage == "epw-ibte":
                epw["mob_maxiter"] = 20
        result["groups"] = {"inputepw": epw}
        return result
    if stage == "matdyn":
        result["assets"]["fc"] = DIGEST
    if stage == "q2r":
        result["assets"].update({"dyn0": DIGEST, "dyn1": DIGEST})
    result["groups"] = {
        "ph": {"inputph": dict(tr2_ph=1e-12, fildyn="dyn", fildvscf="dvscf", epsil=False, nq1=2, nq2=2, nq3=2)},
        "projwfc": {"projwfc": dict(filpdos="pdos", deltae=0.1)},
        "dos": {"dos": dict(fildos="total", deltae=0.1)},
        "bands-pp": {"bands": dict(filband="bands.dat")},
        "q2r": {"input": dict(fildyn="dyn", flfrc="fc", zasr="crystal")},
        "matdyn": {"input": dict(flfrc="fc", asr="crystal", flfrq="freq", flvec="modes.dat")},
    }[stage]
    if stage == "matdyn":
        result["path"] = [[0, 0, 0, 10], [0.5, 0, 0, 1]]
    return result
