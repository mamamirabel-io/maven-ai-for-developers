Homework Assignment: Smart Tutor Chat Agent

## General Description

To complete the homework faster, you can take any of the provided examples and modify them to match your use case:
https://github.com/GOMAN-AI/crewai-workshop

For inspiration on agent architectures and patterns, here’s an excellent resource:
https://www.anthropic.com/engineering/building-effective-agents

We are building a Smart Tutor chat window — a new feature for the WordPan application.

Imagine a single chat interface where a user can have a conversation, but this chat is intelligent. If the user types, "How do you say 'book' in German?", the chat understands this is a translation request and provides the answer. If the user says, "Give me a new word to learn," the chat recognizes this different intent and offers a new vocabulary word in a special format.

This assignment is about designing the "brain" behind this chat. You'll be figuring out how to make the chat smart enough to distinguish between different user needs, how to respond in the most helpful way for each one, and how to use tools to take real actions like saving words to the user's flashcard deck.

### What You Will Learn

This assignment covers fundamental agent patterns that apply to any AI application, not just language learning. By the end, you will have hands-on experience with intent recognition and routing, specialized agent design, tool use (function calling) with real side effects, adaptive UI that responds to structured data, and conversation context management.

## Core Concepts

This assignment moves beyond a single agent. You will be designing a system based on these ideas:

Intent Recognition (The "Router"): Instead of a single-purpose AI, your chat will feature a "router" or "dispatcher." Its main job is to first understand what the user is asking for. Are they asking for a translation, a new word to learn, or something else entirely?

Specialized Helpers (Agents): Once the intent is recognized, the router passes the request to the correct "specialist" agent. You'll design at least two: one for handling translations and another for suggesting new vocabulary words.

Tool Use (Actions with Side Effects): Some agents don't just generate text — they take actions. Your system will include tools that can save word pairs to the user's flashcard deck. This is where agents become truly useful.

Contextual Responses: The chat interface should feel "smart." This means it needs to understand the type of response it gets from the AI. A simple translation should just appear as a normal text message. But a "new word" suggestion should be treated as a special piece of data.

Adaptive UI: Following the idea of contextual responses, your UI should adapt to the data it receives. If the AI provides a "new word" suggestion, the chat should render a special card or component. This card could include the word, its definition, and an interactive button like "Add to my list," creating a richer experience than just plain text.

Conversation Context (Chat History): Like any good chat, yours should remember the conversation. This history should be fed back to the AI system so it can understand the context of new questions and provide more relevant answers.

Domain Limitation (Guardrails): The tutor is a language tutor — not a general assistant. It should refuse off-topic requests gracefully, redirecting users back to language-related topics.

## Part 1: Chat Interface & Tutor Router

### 1.1 Chat Management UI

Build a new "Chat" section in the WordPan application with the following capabilities:

A chat list sidebar showing all previous conversations, sorted by most recent.

The ability to create a new chat (each chat starts with an empty conversation).

The ability to delete a chat.

Each chat should persist its message history (store in Supabase).

Display messages in a familiar chat UI: user messages on one side, assistant responses on the other.

### 1.2 The Router Agent

Implement an AI agent that acts as a language tutor with routing capabilities. When a user sends a message, the router should:

Recognize the intent — Is the user asking for a translation? Requesting a new word? Making an off-topic request?

Delegate to the right specialist — Pass the request to the correct specialized agent or tool.

Enforce domain boundaries — If the request is not language-related, the tutor should refuse gracefully.

What the tutor CAN do:

Translate words and phrases between the user's native language and target language.

Explain grammar rules, verb conjugations, and sentence structure.

Provide example sentences and usage context for vocabulary.

Help the user practice by correcting their attempts at writing in the target language.

Suggest new vocabulary words to learn.

Save words to the user's flashcard deck.

Discuss cultural context relevant to language usage (e.g., formal vs. informal speech).

What the tutor CANNOT do:

Answer general knowledge questions unrelated to language (e.g., recipes, math, coding).

Provide opinions on non-language topics.

Engage in casual conversation that is not related to language learning.

Example Interactions

User: "How do I say 'good morning' in Polish?"
Tutor:  [Router → Translation Agent] "'Good morning' in Polish is 'Dzień dobry'. It literally translates to 'good day'..."

User: "Give me a new word to learn."
Tutor:  [Router → Vocabulary Agent] Renders a special word card with the word, translation, example sentence, and an "Add to my list" button.

User: "Can you give me a recipe for pierogi?"
Tutor:  "I appreciate your interest in Polish culture! However, I'm your language tutor and can only help with language-related questions. I can teach you the word 'pierogi' and related food vocabulary in Polish if you'd like!"

### 1.3 Technical Requirements

System Prompt: Design a system prompt that constrains the agent to language-related topics only. The prompt should define the agent's persona, capabilities, and boundaries clearly.

Conversation History: Send the full conversation history with each API call so the model maintains context across turns.

API Integration: Use any LLM provider (GROQ free tier recommended, but OpenAI, Anthropic, or others are also acceptable).

Error Handling: Handle API failures, rate limits, and timeouts gracefully with user-friendly messages.

Loading States: Show a typing indicator or loading state while waiting for the agent's response.

## Part 2: Save Word Tool

Extend your tutor agent with a tool that allows it to save word pairs directly to the user's flashcard deck. This introduces the concept of agents taking actions with real side effects.

### 2.1 How It Works

During a conversation, whenever the tutor teaches the user a new word or translation, the agent should offer to save it to their personal dictionary. The user can also explicitly ask the agent to save a word. This tool should be available to any of your specialized agents — the translation agent and the vocabulary agent should both be able to save words.

Example Interaction

User: "How do I say 'thank you' in Polish?"

Tutor: "'Thank you' in Polish is 'Dziękuję'. Would you like me to save this word to your flashcard deck?"

User: "Yes, save it!"

Tutor: " Done! I've added 'thank you → dziękuję' to your flashcard deck. You'll see it in your next practice session."

### 2.2 Technical Requirements

Define a Tool Schema: Create a function/tool definition (following your LLM provider's tool calling format) for a save_word_pair tool. It should accept parameters: source_word (string), translated_word (string), and optionally context_sentence (string).

Implement the Tool Handler: When the LLM invokes the tool, your backend should write the word pair to the user's word pairs table in Supabase.

Return Confirmation: After successfully saving, return a confirmation to the agent so it can inform the user.

Duplicate Handling: If the word pair already exists in the user's deck, the agent should let the user know rather than creating a duplicate.

### 2.3 Tool Definition Example

Below is a reference for how your tool definition might look. Adapt it to your chosen LLM provider:

JSON
{
  "name": "save_word_pair",
  "description": "Save a word and its translation to the user's personal flashcard deck for future practice.",
  "parameters": {
    "type": "object",
    "properties": {
      "source_word": {
        "type": "string",
        "description": "The word in the user's native language"
      },
      "translated_word": {
        "type": "string",
        "description": "The translation in the target language"
      },
      "context_sentence": {
        "type": "string",
        "description": "An example sentence using the word"
      }
    },
    "required": ["source_word", "translated_word"]
  }
}

## Adaptive UI: Rendering Structured Responses

This is a cross-cutting concern that applies to all parts. Your chat should not just render plain text — it should adapt its UI based on the type of response.

Translation responses → Render as normal chat messages.

New word suggestions → Render as a special word card component with the word, translation, example sentence, and an "Add to my list" button.

Save confirmations → Show a success indicator (e.g., a checkmark or toast notification).

The key idea: your AI system should return structured data (not just plain text) for certain response types, and your frontend should know how to render each type differently.

## Stretch Goals (Optional)

These are not required but will demonstrate deeper understanding of agent patterns:

Bilingual Chat Agent: An agent that takes your chat in your native language and replies in both your native and target languages.

Example Sentence Agent: A dedicated agent that only provides example sentences for a given word. Your router would need to learn to call this.

Difficulty Adaptation: The agent adjusts the complexity of its translations based on the user's level (beginner gets simpler sentences, advanced gets more natural phrasing).

## Deliverables

Feature code committed to your repository on a branch named feature/chat-agent.

A screen recording (or GIF) demonstrating your chat feature in action. The recording must show:

A successful translation request (e.g., "How do you say 'hello' in Spanish?").

A successful "new word" request (e.g., "Give me a new word to learn.").

The custom UI component rendering only for the "new word" response.

The save word tool in action (a word being saved to the user's deck).

An off-topic request being refused gracefully.

A view of your AI trace (e.g., in Phoenix) showing the router agent successfully delegating tasks to the correct specialized agents.

### Tips for Success
Start with the chat UI and basic router, then add one specialist at a time. T

Good luck, and have fun building your first AI agentic system! 