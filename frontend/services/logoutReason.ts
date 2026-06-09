// Plain module-level holder for the one-time "why were you logged out" reason.
// Lives in JS memory, so it survives logout()'s localStorage.clear(), route
// navigation, redirect wars, and component remounts — unlike storage or a
// reactive store snapshot. SessionGuard sets it BEFORE logout(); the login
// screen consumes it at mount (useState initializer) and clears it on success.
let _reason: 'forced' | 'inactivity' | null = null;

export const setPendingLogoutReason = (r: 'forced' | 'inactivity' | null) => {
  _reason = r;
};

export const getPendingLogoutReason = (): 'forced' | 'inactivity' | null => _reason;

export const clearPendingLogoutReason = () => {
  _reason = null;
};
