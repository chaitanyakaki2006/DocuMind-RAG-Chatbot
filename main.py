
from langchain_ollama import ChatOllama
from backend.config import settings


def main() -> None:
    print("Starting DocuMind Chatbot...")
    print("Connecting to Ollama...")

    llm = ChatOllama(
        model=settings.llm_model,
        base_url=settings.ollama_base_url,
        temperature=0.7,
    )
    question = "What is Retrieval Augmented Generation?"

    print("Sending question to Llama 3.2...")
    response = llm.invoke(question)

    print("\nAI RESPONSE:")
    print(response.content)


if __name__ == "__main__":
    main()
