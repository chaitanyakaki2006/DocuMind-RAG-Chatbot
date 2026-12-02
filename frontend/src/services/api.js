import { http } from "./http.js";

export const ask = async (
  question,
  conversationId,
  documentId,
  mode = "document",
) => {
  const response = await http.post("/chat", {
    question,
    conversation_id: conversationId,
    document_id: documentId,
    mode,
  });

  return response.data;
};

export const uploadPdf = async (file) => {
  const formData = new FormData();
  formData.append("file", file);

  const response = await http.post("/v1/upload", formData);

  return response.data;
};