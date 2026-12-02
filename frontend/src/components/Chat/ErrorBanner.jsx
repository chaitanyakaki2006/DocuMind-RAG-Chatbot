const ErrorBanner = ({ error }) => (
  <div className="error-banner" role="alert">
    <span className="error-banner-mark">!</span>
    <span>{error}</span>
  </div>
);

export default ErrorBanner;
