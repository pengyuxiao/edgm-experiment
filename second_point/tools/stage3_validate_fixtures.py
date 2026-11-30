"""Run artificial diagnostic fixtures; all feedback remains synthetic."""
import argparse
from pathlib import Path
from edgm_second.environment import PROJECT
from edgm_second.diagnostic_fixtures import run


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out-dir',required=True,type=Path)
    root=parser.parse_args().out_dir.resolve();assert root.is_relative_to(PROJECT)
    run(root)
    print('18 SYNTHETIC_FIXTURE cases, signature isolation and three-observation branches passed.')


if __name__=='__main__':main()
