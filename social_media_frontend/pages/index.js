import React, { useState, useEffect, useCallback } from 'react';
import {
  createPost,
  deletePost,
  fetchPosts,
  getCurrentUser,
  likePost,
  loginUser,
  registerUser,
  setAuthToken,
} from '../utils/api';

export default function HomePage() {
  const [user, setUser] = useState(null);
  const [posts, setPosts] = useState([]);
  const [authMode, setAuthMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [caption, setCaption] = useState('');
  const [error, setError] = useState('');
  const [statusMsg, setStatusMsg] = useState('');

  const loadPosts = useCallback(async () => {
    try {
      const data = await fetchPosts();
      setPosts(data);
    } catch {
      setError('Could not load posts from Django API.');
    }
  }, []);

  useEffect(() => {
    const savedToken = typeof window !== 'undefined' ? localStorage.getItem('auth_token') : null;
    if (savedToken) {
      setAuthToken(savedToken);
      getCurrentUser()
        .then((u) => setUser(u))
        .catch(() => {
          localStorage.removeItem('auth_token');
          setAuthToken(null);
        });
    }
    loadPosts();
  }, [loadPosts]);

  const handleAuth = async (e) => {
    e.preventDefault();
    setError('');
    setStatusMsg('');
    try {
      const data =
        authMode === 'register'
          ? await registerUser(email, password)
          : await loginUser(email, password);
      localStorage.setItem('auth_token', data.token);
      setAuthToken(data.token);
      setUser(data.user);
      setEmail('');
      setPassword('');
    } catch (err) {
      const detail = err.response?.data;
      setError(typeof detail === 'object' ? JSON.stringify(detail) : 'Authentication failed.');
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('auth_token');
    setAuthToken(null);
    setUser(null);
  };

  const handleCreatePost = async (e) => {
    e.preventDefault();
    if (!caption.trim()) return;
    setError('');
    try {
      await createPost(caption.trim());
      setCaption('');
      await loadPosts();
    } catch {
      setError('Failed to create post.');
    }
  };

  const handleLike = async (postId) => {
    setError('');
    setStatusMsg('');
    try {
      await likePost(postId);
      setStatusMsg(`Like queued via RabbitMQ for post #${postId}...`);
      // Refresh after async RabbitMQ -> Flask -> Redis Pub/Sub -> Django sync completes
      setTimeout(() => {
        loadPosts();
        setStatusMsg('');
      }, 600);
    } catch {
      setError('Login required to like posts, or broker unavailable.');
    }
  };

  const handleDelete = async (postId) => {
    setError('');
    try {
      await deletePost(postId);
      await loadPosts();
    } catch {
      setError('Could not delete post.');
    }
  };

  return (
    <main style={{ maxWidth: 680, margin: '32px auto', padding: '0 16px', fontFamily: 'system-ui, sans-serif' }}>
      <header style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 24 }}>
        <h1 style={{ margin: 0 }}>Social Media Feed</h1>
        {user && (
          <div>
            <span style={{ marginRight: 12, color: '#444' }}>{user.email}</span>
            <button onClick={handleLogout}>Log out</button>
          </div>
        )}
      </header>

      {error && (
        <p style={{ background: '#fee2e2', color: '#991b1b', padding: 10, borderRadius: 6 }}>{error}</p>
      )}
      {statusMsg && (
        <p style={{ background: '#e0f2fe', color: '#075985', padding: 10, borderRadius: 6 }}>{statusMsg}</p>
      )}

      {!user ? (
        <section style={{ border: '1px solid #ddd', borderRadius: 8, padding: 16, marginBottom: 24 }}>
          <h2 style={{ marginTop: 0 }}>{authMode === 'login' ? 'Log in' : 'Create account'}</h2>
          <form onSubmit={handleAuth} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <input
              type="email"
              placeholder="Email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              style={{ padding: 8 }}
            />
            <input
              type="password"
              placeholder="Password (min 8 chars)"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              style={{ padding: 8 }}
            />
            <button type="submit" style={{ padding: 10, cursor: 'pointer' }}>
              {authMode === 'login' ? 'Log in' : 'Register'}
            </button>
          </form>
          <button
            onClick={() => setAuthMode(authMode === 'login' ? 'register' : 'login')}
            style={{ marginTop: 10, background: 'none', border: 'none', color: '#2563eb', cursor: 'pointer' }}
          >
            {authMode === 'login' ? 'Need an account? Register' : 'Already have an account? Log in'}
          </button>
        </section>
      ) : (
        <form onSubmit={handleCreatePost} style={{ display: 'flex', gap: 8, marginBottom: 24 }}>
          <input
            type="text"
            placeholder="Write a post caption..."
            value={caption}
            onChange={(e) => setCaption(e.target.value)}
            style={{ flex: 1, padding: 10 }}
          />
          <button type="submit" style={{ padding: '10px 16px', cursor: 'pointer' }}>Post</button>
        </form>
      )}

      <section>
        {posts.length === 0 ? (
          <p style={{ color: '#666' }}>No posts yet. Log in and publish the first one!</p>
        ) : (
          posts.map((post) => (
            <article
              key={post.id}
              style={{ border: '1px solid #e5e7eb', borderRadius: 8, padding: 14, marginBottom: 12 }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13, color: '#555' }}>
                <strong>{post.owner_email}</strong>
                <span>{new Date(post.created_at).toLocaleString()}</span>
              </div>
              <p style={{ margin: '10px 0' }}>{post.caption}</p>
              <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
                <button onClick={() => handleLike(post.id)} disabled={!user} style={{ cursor: 'pointer' }}>
                  Like ({post.likes})
                </button>
                {user && user.id === post.owner && (
                  <button onClick={() => handleDelete(post.id)} style={{ color: '#b91c1c', cursor: 'pointer' }}>
                    Delete
                  </button>
                )}
              </div>
            </article>
          ))
        )}
      </section>
    </main>
  );
}
