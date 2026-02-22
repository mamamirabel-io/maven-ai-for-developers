from typing import List

from crewai import Agent, Crew, Process, Task
from crewai.agents.agent_builder.base_agent import BaseAgent
from crewai.project import CrewBase, agent, crew, task

from src.crews.base.llm import DEFAULT_LLM
from src.crews.tools.save_word_pair_tool import SaveWordPairTool
from src.crews.tutor_translation_crew.schemas import TutorTextResponse


@CrewBase
class TutorTranslationCrew:
    agents: List[BaseAgent]
    tasks: List[Task]

    def _build_tools(self) -> list[SaveWordPairTool]:
        user_id = str(getattr(self, "user_id", "") or "")
        user_token = str(getattr(self, "user_token", "") or "")

        if not user_id or not user_token:
            return []

        return [SaveWordPairTool(user_id=user_id, user_token=user_token)]

    @agent
    def translation_specialist(self) -> Agent:
        return Agent(
            config=self.agents_config["translation_specialist"],
            llm=DEFAULT_LLM,
            tools=self._build_tools(),
        )

    @task
    def answer_translation(self) -> Task:
        return Task(
            config=self.tasks_config["answer_translation"],
            output_pydantic=TutorTextResponse,
        )

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
        )
