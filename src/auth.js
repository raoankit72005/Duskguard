import {
  CognitoUserPool,
  CognitoUser,
  AuthenticationDetails,
} from "amazon-cognito-identity-js";
const env = import.meta.env;
export const demo = env.DEV && !env.VITE_API;
export const configured =
  demo || Boolean(env.VITE_POOL && env.VITE_CLIENT && env.VITE_API);
const pool =
  !demo &&
  configured &&
  new CognitoUserPool({ UserPoolId: env.VITE_POOL, ClientId: env.VITE_CLIENT });
export function current() {
  return demo || pool?.getCurrentUser?.();
}
let pending;
export function login(email, password, change) {
  return new Promise((resolve, reject) => {
    const user = change
      ? pending
      : new CognitoUser({ Username: email.trim(), Pool: pool });
    const callbacks = {
      onSuccess: () => resolve(true),
      onFailure: reject,
      newPasswordRequired: () => {
        pending = user;
        resolve(false);
      },
    };
    if (change) user.completeNewPasswordChallenge(password, {}, callbacks);
    else
      user.authenticateUser(
        new AuthenticationDetails({
          Username: email.trim(),
          Password: password,
        }),
        callbacks,
      );
  });
}
function token() {
  return new Promise((resolve, reject) => {
    const user = current();
    if (!user) return reject(Error("Sign in again"));
    user.getSession((err, s) =>
      err ? reject(err) : resolve(s.getIdToken().getJwtToken()),
    );
  });
}
export async function request(body, incident, attempts = 2) {
  const headers = { "Content-Type": "application/json" };
  if (!demo && !incident) headers.Authorization = "Bearer " + (await token());
  const res = await fetch(
    (demo ? "/demo" : env.VITE_API) + (incident ? "/incident" : "/journey"),
    {
      method: "POST",
      headers,
      body: JSON.stringify(incident ? { ...body, token: incident } : body),
      signal: AbortSignal.timeout(27000),
    },
  );
  const data = await res.json();
  if (res.status === 409 && attempts > 0)
    return request(body, incident, attempts - 1);
  if (!res.ok) throw Error(data.error || data.message || "Request failed");
  return data;
}

export function signUp(email, password) {
  return new Promise((resolve, reject) =>
    pool.signUp(email.trim(), password, [], [], (e, r) =>
      e ? reject(e) : resolve(r),
    ),
  );
}
export function verify(email, code) {
  const user = new CognitoUser({ Username: email.trim(), Pool: pool });
  return new Promise((resolve, reject) =>
    user.confirmRegistration(code.trim(), false, (e, r) =>
      e ? reject(e) : resolve(r),
    ),
  );
}
