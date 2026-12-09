import axios from 'axios';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

const api = axios.create({
  baseURL: API_BASE,
  headers: { 'Content-Type': 'application/json' },
});

export function setAuthToken(token) {
  if (token) {
    api.defaults.headers.common['Authorization'] = `Token ${token}`;
  } else {
    delete api.defaults.headers.common['Authorization'];
  }
}

export async function registerUser(email, password) {
  const { data } = await api.post('/api/users/register/', { email, password });
  return data;
}

export async function loginUser(email, password) {
  const { data } = await api.post('/api/users/login/', { email, password });
  return data;
}

export async function getCurrentUser() {
  const { data } = await api.get('/api/users/me/');
  return data;
}

export async function fetchPosts() {
  const { data } = await api.get('/api/posts/');
  return data;
}

export async function createPost(caption) {
  const { data } = await api.post('/api/posts/', { caption });
  return data;
}

export async function deletePost(postId) {
  await api.delete(`/api/posts/${postId}/`);
}

export async function likePost(postId) {
  const { data } = await api.post(`/api/posts/${postId}/like/`);
  return data;
}
