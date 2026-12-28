"""Small lexical retrieval + extractive grounded answers, no model knowledge fallback."""
import json
from pathlib import Path
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda

ROOT = Path(__file__).resolve().parents[2]

class FAQ:
    def __init__(self):
        self.rows = json.loads((ROOT / "data/faq.json").read_text())
        self.chain = RunnableLambda(self.retrieve) | RunnableLambda(self.answer)

    def retrieve(self, question):
        q = question.casefold()
        # A diagnosis-dependent repair quote must never be answered with a visit fee.
        if any(t in q for t in ["repair cost", "repair price", "repair charge", "मरम्मत", "ठीक करने"]):
            return []
        matches = [r for r in self.rows if any(k in q for k in r["keywords"])]
        return [Document(page_content=r["answer"], metadata={"source": r["id"]}) for r in matches]

    @staticmethod
    def answer(docs):
        if len(docs) != 1:
            return {"answer": "I do not have that information in our FAQ. I will pass your question to a human.", "sources": [], "handoff": True}
        return {"answer": docs[0].page_content, "sources": [docs[0].metadata["source"]], "handoff": False}

    def ask(self, question):
        return self.chain.invoke(question)
