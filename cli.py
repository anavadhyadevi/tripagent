"""Interactive terminal chat for TripAgent."""
from __future__ import annotations
import os
from pathlib import Path
from trip_agent.config import Config
from trip_agent.harness.agent import TripAgent
from trip_agent.harness.logger import StepLogger
from trip_agent.harness.permissions import CLIApprovalHandler
from trip_agent.harness.reviewer import ReviewerAgent
from trip_agent.harness.state import AgentState
from trip_agent.llm.factory import create_client
from trip_agent.memory.store import MemoryStore
from trip_agent.providers.fixtures import FixtureProviders
from trip_agent.providers.live import LiveProviderBundle


def build_agent(config: Config) -> TripAgent:
    """Wire configured model, public map providers, memory, and reviewer."""
    if os.getenv("MAP_BACKEND", "live").casefold() == "fixture":
        provider=FixtureProviders()
    else:
        provider=LiveProviderBundle(expiry_s=config.cache_expiry_seconds)
    client=create_client(config)
    reviewer=ReviewerAgent(create_client(config),provider) if config.enable_reviewer else None
    return TripAgent(client,provider=provider,max_steps=config.max_steps,context_budget=max(1000,config.num_ctx-512),approval_handler=CLIApprovalHandler(),memory=MemoryStore(),reviewer=reviewer)


def main() -> int:
    config=Config.from_env()
    agent=build_agent(config)
    state=AgentState()
    print("TripAgent is ready. Type 'exit' to quit.")
    while True:
        try: message=input("You: ").strip()
        except (EOFError,KeyboardInterrupt):
            print(); return 0
        if message.casefold() in {"exit","quit"}: return 0
        if not message: continue
        result=agent.run(message,state)
        while result.pending:
            pending=result.pending
            if pending.get("kind") == "ask_user":
                print("TripAgent asks:",pending.get("question","Please clarify."))
                options=pending.get("options",[])
                if options:
                    for index,option in enumerate(options,1): print(f"  {index}. {option}")
                try: answer=input("Answer: ").strip()
                except (EOFError,KeyboardInterrupt): answer=""
                result=agent.resume(state,answer)
            elif pending.get("kind") == "approval":
                print("Approval needed:",pending.get("question"),pending.get("arguments",{}))
                try: answer=input("Approve? [y/N] ").strip().casefold() in {"y","yes"}
                except (EOFError,KeyboardInterrupt): answer=False
                result=agent.resume(state,answer)
            else:
                break
        if result.final_answer:
            print("TripAgent:",result.final_answer)
        if result.log_path and Path(result.log_path).exists():
            print("Step trace:")
            for line in StepLogger.render(result.log_path): print(" ",line)
        if result.pending and result.pending.get("kind")=="step_limit":
            print("The step limit was reached; this plan has not been presented as verified.")


if __name__ == "__main__":
    raise SystemExit(main())
