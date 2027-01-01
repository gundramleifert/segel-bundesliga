import { Navigate, useLocation } from "react-router-dom";

import { signInPath } from "../lib/signIn";

/** A page behind sign-in, for a guest: the sign-in page, which returns here afterwards
 *  (Story Z-1, REVIEW_2027-01 F.12). */
export function SignInRedirect() {
  return <Navigate to={signInPath(useLocation())} replace />;
}
