import os
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()

llm = ChatGoogleGenerativeAI(
    model=os.getenv("GEMINI_MODEL")
)

def ask_ai(prompt):
    result = llm.invoke(prompt)

    if isinstance(result.content, str):
        return result.content

    return "\n".join(
        block["text"]
        for block in result.content
        if isinstance(block, dict)
        and block.get("type") == "text"
    )

if __name__ == "__main__":
    print(ask_ai("Say hello from ApplyMate AI"))