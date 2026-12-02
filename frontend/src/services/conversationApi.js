import { http } from "./http.js";

export const getConversations = async (query = "") => {
  const response = await http.get("/conversations", {
    params: query ? { q: query } : undefined,
  });
  return response.data;
};

export const postConversation = async (conversation = {}) => {
  const response = await http.post("/conversations", conversation);
  return response.data;
};

export const getConversation = async (conversationId) => {
  const response = await http.get(`/conversations/${conversationId}`);
  return response.data;
};

export const patchConversation = async (conversationId, title) => {
  const response = await http.patch(`/conversations/${conversationId}`, { title });
  return response.data;
};

export const removeConversation = async (conversationId) => {
  await http.delete(`/conversations/${conversationId}`);
};
