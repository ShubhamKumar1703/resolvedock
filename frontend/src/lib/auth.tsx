"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import {
  onIdTokenChanged,
  signInWithEmailAndPassword,
  signOut as firebaseSignOut,
  type User,
} from "firebase/auth";
import { ApiError, fetchCurrentActor } from "@/lib/api";
import {
  getFirebaseAuth,
  getMissingFirebaseEnvKeys,
  isFirebaseConfigured,
} from "@/lib/firebase";
import type { ActorProfile } from "@/types/auth";

interface AuthContextValue {
  firebaseUser: User | null;
  profile: ActorProfile | null;
  loading: boolean;
  error: string | null;
  firebaseConfigured: boolean;
  missingConfigKeys: string[];
  signIn: (email: string, password: string) => Promise<ActorProfile>;
  signOut: () => Promise<void>;
  getIdToken: (forceRefresh?: boolean) => Promise<string | null>;
  clearError: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function mapAuthError(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 401) {
      return "Your session is invalid or expired. Please sign in again.";
    }
    if (err.status === 403) {
      return err.message;
    }
    return err.message;
  }

  if (typeof err === "object" && err !== null && "code" in err) {
    const code = String((err as { code: unknown }).code);
    switch (code) {
      case "auth/invalid-credential":
      case "auth/wrong-password":
      case "auth/user-not-found":
        return "Invalid email or password.";
      case "auth/invalid-email":
        return "Enter a valid email address.";
      case "auth/user-disabled":
        return "This account has been disabled by an administrator.";
      case "auth/too-many-requests":
        return "Too many failed sign-in attempts. Please wait and try again.";
      case "auth/network-request-failed":
        return "Network error communicating with Firebase Authentication.";
      default:
        return err instanceof Error ? err.message : "Authentication failed.";
    }
  }

  return err instanceof Error ? err.message : "Authentication failed.";
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const configured = isFirebaseConfigured();
  const missingKeys = useMemo(() => getMissingFirebaseEnvKeys(), []);

  const [firebaseUser, setFirebaseUser] = useState<User | null>(null);
  const [profile, setProfile] = useState<ActorProfile | null>(null);
  const [loading, setLoading] = useState<boolean>(configured);
  const [error, setError] = useState<string | null>(null);

  const getIdToken = useCallback(
    async (forceRefresh = false): Promise<string | null> => {
      if (!configured) return null;
      const auth = getFirebaseAuth();
      const user = auth.currentUser;
      if (!user) return null;
      return user.getIdToken(forceRefresh);
    },
    [configured]
  );

  useEffect(() => {
    if (!configured) {
      setLoading(false);
      return;
    }

    const auth = getFirebaseAuth();
    let cancelled = false;

    const unsubscribe = onIdTokenChanged(auth, async (user) => {
      if (cancelled) return;
      setFirebaseUser(user);

      if (!user) {
        setProfile(null);
        setLoading(false);
        return;
      }

      setLoading(true);
      try {
        const verifiedProfile = await fetchCurrentActor((force) =>
          user.getIdToken(force)
        );
        if (!cancelled) {
          setProfile(verifiedProfile);
          setError(null);
        }
      } catch (err) {
        if (!cancelled) {
          setProfile(null);
          setError(mapAuthError(err));
          if (err instanceof ApiError && err.status === 401) {
            await firebaseSignOut(auth).catch(() => undefined);
          }
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    });

    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, [configured]);

  const signIn = useCallback(
    async (email: string, password: string): Promise<ActorProfile> => {
      if (!configured) {
        throw new Error(
          `Firebase client is not configured. Missing: ${missingKeys.join(", ")}`
        );
      }
      setError(null);
      setLoading(true);
      try {
        const auth = getFirebaseAuth();
        const credential = await signInWithEmailAndPassword(
          auth,
          email.trim(),
          password
        );
        const verifiedProfile = await fetchCurrentActor((force) =>
          credential.user.getIdToken(force)
        );
        setFirebaseUser(credential.user);
        setProfile(verifiedProfile);
        return verifiedProfile;
      } catch (err) {
        const message = mapAuthError(err);
        setError(message);
        setProfile(null);
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          await firebaseSignOut(getFirebaseAuth()).catch(() => undefined);
          setFirebaseUser(null);
        }
        throw new Error(message);
      } finally {
        setLoading(false);
      }
    },
    [configured, missingKeys]
  );

  const signOut = useCallback(async () => {
    if (!configured) return;
    setError(null);
    await firebaseSignOut(getFirebaseAuth());
    setFirebaseUser(null);
    setProfile(null);
  }, [configured]);

  const clearError = useCallback(() => setError(null), []);

  const value = useMemo<AuthContextValue>(
    () => ({
      firebaseUser,
      profile,
      loading,
      error,
      firebaseConfigured: configured,
      missingConfigKeys: missingKeys,
      signIn,
      signOut,
      getIdToken,
      clearError,
    }),
    [
      firebaseUser,
      profile,
      loading,
      error,
      configured,
      missingKeys,
      signIn,
      signOut,
      getIdToken,
      clearError,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside <AuthProvider>.");
  }
  return ctx;
}
