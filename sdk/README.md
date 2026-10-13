# React integration surface

Copy or import `frontend/src/auth.tsx` into a same-origin React application. Wrap the router in `AuthProvider`; use `useAuth` and `ProtectedRoute`. `api` sends credentials and obtains a synchronizer CSRF token for mutations. `AuthForm` in `frontend/src/App.tsx` supports login, registration, recovery and verification, and requires React Router and the Button component.

No tokens enter localStorage. Paths currently use `/api`; reverse-proxy that path to AuthForge. A separately published React package and automated SDK generation are future packaging work; this directory does not claim to be a published package.
