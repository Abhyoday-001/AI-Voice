"""Repeatable real PostgreSQL/MongoDB demonstration. Defaults to offline extraction."""
import argparse
from shramii.service_demo import run_service_demo

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', choices=['offline','gemini','openai'], default='offline')
    args = parser.parse_args()
    run_service_demo(args.model)
