import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <div className="container-xl py-5 text-center">
      <div className="display-4 fw-bold text-primary">404</div>
      <p className="text-secondary">This page does not exist.</p>
      <Link to="/" className="btn btn-primary">Go home</Link>
    </div>
  );
}
