import { create } from "zustand";
import { devtools } from "zustand/middleware";
import {
  getConversation,
  getConversations,
  patchConversation,
  postConversation,
  removeConversation,
} from "../services/conversationApi.js";
import { ask, uploadPdf as uploadPdfRequest } from "../services/api.js";
import { v4 as uuidv4 } from "uuid";

let conversationsRequestId = 0;
let conversationRequestId = 0;

const errorMessage = (error, fallback) => {
  const detail = error?.response?.data?.detail;
  return (typeof detail === "string" && detail) || error?.message || fallback;
};

const titleFromQuestion = (question) => {
  const title = question.trim().replace(/\s+/g, " ");
  return title.length > 60 ? `${title.slice(0, 57).trimEnd()}...` : title;
};

export const useChatStore = create(
  devtools((set, get) => ({
    conversationId: undefined,
    conversationTitle: "",
    conversationDocumentId: null,
    loadedConversationId: null,
    chatMode: "hybrid",
    historyQuery: "",
    messages: [],
    loading: false,
    loadingConversation: false,
    error: null,
    uploadedDocument: null,
    uploadingDocument: false,
    uploadError: null,
    conversations: [],
    conversationsLoading: false,
    conversationsLoaded: false,
    historyError: null,

    async fetchConversations(query = "") {
      const requestId = ++conversationsRequestId;
      set({ conversationsLoading: true, historyError: null, historyQuery: query });
      try {
        const conversations = await getConversations(query);
        if (requestId === conversationsRequestId) {
          set({ conversations, conversationsLoaded: true });
        }
        return conversations;
      } catch (error) {
        if (requestId === conversationsRequestId) {
          set({
            conversationsLoaded: true,
            historyError: errorMessage(error, "Could not load conversation history."),
          });
        }
        return undefined;
      } finally {
        if (requestId === conversationsRequestId) {
          set({ conversationsLoading: false });
        }
      }
    },

    async createConversation(options = {}) {
      const requestId = ++conversationRequestId;
      try {
        const conversation = await postConversation({
          document_id: options.documentId || null,
        });
        if (requestId !== conversationRequestId) return undefined;
        set((state) => ({
          conversationId: conversation.id,
          conversationTitle: conversation.title,
          conversationDocumentId: conversation.document_id || null,
          loadedConversationId: conversation.id,
          messages: [],
          loading: false,
          loadingConversation: false,
          error: null,
          conversations: [
            conversation,
            ...state.conversations.filter((item) => item.id !== conversation.id),
          ],
          historyError: null,
        }));
        await get().fetchConversations(get().historyQuery);
        return conversation;
      } catch (error) {
        if (requestId === conversationRequestId) {
          set({
            historyError: errorMessage(error, "Could not create a new conversation."),
          });
        }
        return undefined;
      }
    },

    async loadConversation(conversationId) {
      const requestId = ++conversationRequestId;
      set({
        conversationId,
        conversationTitle: "",
        conversationDocumentId: null,
        loadedConversationId: null,
        messages: [],
        loading: false,
        loadingConversation: true,
        error: null,
      });
      try {
        const conversation = await getConversation(conversationId);
        if (requestId !== conversationRequestId) return undefined;
        if (
          conversation?.id !== conversationId ||
          !Array.isArray(conversation.messages)
        ) {
          throw new Error("The conversation API returned an invalid response.");
        }
        const messages = conversation.messages.map((message) => ({
          id: message.id,
          role: message.role,
          text: message.content,
          source_pages: Array.isArray(message.source_pages)
            ? message.source_pages
            : [],
          answer_source: message.answer_source || null,
          created_at: message.created_at,
        }));
        set({
          conversationId: conversation.id,
          conversationTitle: conversation.title,
          conversationDocumentId: conversation.document_id || null,
          loadedConversationId: conversation.id,
          messages,
          loadingConversation: false,
          error: null,
        });
        return conversation;
      } catch (error) {
        if (requestId === conversationRequestId) {
          set({
            loadingConversation: false,
            error: errorMessage(error, "Could not load this conversation."),
          });
        }
        return undefined;
      }
    },

    async renameConversation(conversationId, title) {
      try {
        const conversation = await patchConversation(conversationId, title);
        set((state) => ({
          conversations: state.conversations.map((item) =>
            item.id === conversationId ? { ...item, ...conversation } : item
          ),
          conversationTitle:
            state.conversationId === conversationId
              ? conversation.title
              : state.conversationTitle,
          historyError: null,
        }));
        await get().fetchConversations(get().historyQuery);
        return conversation;
      } catch (error) {
        set({
          historyError: errorMessage(error, "Could not rename this conversation."),
        });
        return undefined;
      }
    },

    async deleteConversation(conversationId) {
      try {
        await removeConversation(conversationId);
        if (get().conversationId === conversationId) conversationRequestId += 1;
        set((state) => ({
          conversations: state.conversations.filter(
            (item) => item.id !== conversationId
          ),
          ...(state.conversationId === conversationId
            ? {
                conversationId: undefined,
                conversationTitle: "",
                conversationDocumentId: null,
                loadedConversationId: null,
                messages: [],
                loading: false,
                loadingConversation: false,
              }
            : {}),
          historyError: null,
        }));
        return true;
      } catch (error) {
        set({
          historyError: errorMessage(error, "Could not delete this conversation."),
        });
        return false;
      }
    },

    clearUploadedDocument: () =>
      set({
        uploadedDocument: null,
        uploadError: null,
      }),

    async uploadDocument(file) {
      if (get().uploadingDocument) return undefined;

      set({
        uploadedDocument: null,
        uploadingDocument: true,
        uploadError: null,
      });

      try {
        const data = await uploadPdfRequest(file);
        if (
          !data ||
          typeof data.document_id !== "string" ||
          !data.document_id.trim() ||
          typeof data.filename !== "string" ||
          !data.filename.trim() ||
          !Number.isInteger(data.inserted_count) ||
          data.inserted_count <= 0
        ) {
          throw new Error("The upload API returned an invalid response.");
        }

        const document = {
          documentId: data.document_id,
          filename: data.filename,
          originalFilename: file.name,
          insertedCount: data.inserted_count,
          sizeBytes: file.size,
        };
        set({ uploadedDocument: document });
        return document;
      } catch (error) {
        set({
          uploadError: errorMessage(error, "PDF upload failed. Please try again."),
        });
        return undefined;
      } finally {
        set({ uploadingDocument: false });
      }
    },

    initConversation: () => {
      conversationRequestId += 1;
      set({
        conversationId: undefined,
        conversationTitle: "",
        conversationDocumentId: null,
        loadedConversationId: null,
        messages: [],
        error: null,
        loading: false,
        loadingConversation: false,
      });
    },

    setChatMode: (chatMode) => set({ chatMode }),

    async sendMessage(text) {
      if (get().loading || get().loadingConversation) return undefined;
      const chatMode = get().chatMode;
      const selectedDocumentId =
        get().conversationDocumentId || get().uploadedDocument?.documentId;
      if (chatMode === "document" && !selectedDocumentId) {
        set({ error: "Please upload a PDF before asking questions." });
        return undefined;
      }

      let conversationId = get().conversationId;
      if (!conversationId) {
        const conversation = await get().createConversation({
          documentId: chatMode === "general" ? null : selectedDocumentId,
        });
        if (!conversation) return undefined;
        conversationId = conversation.id;
      }

      const userMessage = {
        id: uuidv4(),
        role: "user",
        text,
      };
      const placeholderId = uuidv4();
      const documentId =
        get().conversationDocumentId ||
        (chatMode === "general"
          ? null
          : get().uploadedDocument?.documentId);
      const conversationDocumentId =
        get().conversationDocumentId || documentId || null;
      const shouldTitleConversation =
        get().conversationTitle === "New conversation" &&
        !get().messages.some((message) => message.role === "user");
      const generatedTitle = shouldTitleConversation
        ? titleFromQuestion(text)
        : get().conversationTitle;

      set((state) => ({
        messages: [
          ...state.messages,
          userMessage,
          {
            id: placeholderId,
            role: "assistant",
            text: "",
            pending: true,
          },
        ],
        loading: true,
        error: null,
      }));

      try {
        const data = await ask(text, conversationId, documentId, chatMode);
        if (
          !data ||
          data.conversation_id !== conversationId ||
          typeof data.answer !== "string" ||
          !["document", "general"].includes(data.answer_source) ||
          !Array.isArray(data.source_pages) ||
          !data.source_pages.every((page) => Number.isInteger(page) && page > 0)
        ) {
          throw new Error("The chat API returned an invalid response.");
        }

        set((state) => ({
          ...(state.conversationId === conversationId
            ? {
                messages: state.messages.map((message) =>
                  message.id === placeholderId
                    ? {
                        ...message,
                        id: uuidv4(),
                        text: data.answer,
                        source_pages: [...new Set(data.source_pages)],
                        answer_source: data.answer_source,
                        pending: false,
                        animate: true,
                      }
                    : message
                ),
                loading: false,
                conversationDocumentId,
                conversationTitle: generatedTitle,
              }
            : {}),
        }));
        await get().fetchConversations(get().historyQuery);
        return conversationId;
      } catch (error) {
        set((state) => ({
          ...(state.conversationId === conversationId
            ? {
                messages: state.messages.filter(
                  (message) => message.id !== placeholderId
                ),
                loading: false,
                error: errorMessage(error, "Failed to get an answer."),
                conversationTitle: generatedTitle,
              }
            : {}),
        }));
        await get().fetchConversations(get().historyQuery);
        return undefined;
      }
    },

    loadHistory: (conversationId) => get().loadConversation(conversationId),

    clearChat: () =>
      {
        conversationRequestId += 1;
        set({
          conversationId: undefined,
          conversationTitle: "",
          conversationDocumentId: null,
          loadedConversationId: null,
          messages: [],
          error: null,
          loading: false,
          loadingConversation: false,
        });
      },
  }))
);
