import { Moon, Sun, X } from 'lucide-react';

const SettingsDialog = ({
  open,
  onClose,
  theme,
  density,
  error,
  onThemeChange,
  onDensityChange,
}) => {
  if (!open) return null;

  return (
    <div
      className="settings-backdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        className="settings-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="settings-title"
      >
        <header className="settings-dialog-header">
          <div>
            <p className="section-eyebrow">PREFERENCES</p>
            <h2 id="settings-title">Settings</h2>
          </div>
          <button
            type="button"
            className="settings-close-button"
            onClick={onClose}
            aria-label="Close settings"
          >
            <X size={18} />
          </button>
        </header>

        <section className="settings-group" aria-labelledby="appearance-heading">
          <div>
            <h3 id="appearance-heading">Appearance</h3>
            <p>Choose the workspace theme for this browser.</p>
          </div>
          <div className="settings-choice-row">
            <button
              type="button"
              className={`settings-choice ${theme === 'dark' ? 'settings-choice-selected' : ''}`}
              onClick={() => onThemeChange('dark')}
              aria-pressed={theme === 'dark'}
            >
              <Moon size={16} />
              <span>Dark</span>
            </button>
            <button
              type="button"
              className={`settings-choice ${theme === 'light' ? 'settings-choice-selected' : ''}`}
              onClick={() => onThemeChange('light')}
              aria-pressed={theme === 'light'}
            >
              <Sun size={16} />
              <span>Light</span>
            </button>
          </div>
        </section>

        <section className="settings-group" aria-labelledby="display-heading">
          <div>
            <h3 id="display-heading">Chat display</h3>
            <p>Adjust the spacing between messages.</p>
          </div>
          <div className="settings-choice-row">
            <button
              type="button"
              className={`settings-choice ${density === 'comfortable' ? 'settings-choice-selected' : ''}`}
              onClick={() => onDensityChange('comfortable')}
              aria-pressed={density === 'comfortable'}
            >
              <span className="density-preview density-preview-comfortable" aria-hidden="true" />
              <span>Comfortable</span>
            </button>
            <button
              type="button"
              className={`settings-choice ${density === 'compact' ? 'settings-choice-selected' : ''}`}
              onClick={() => onDensityChange('compact')}
              aria-pressed={density === 'compact'}
            >
              <span className="density-preview density-preview-compact" aria-hidden="true" />
              <span>Compact</span>
            </button>
          </div>
        </section>

        <section className="settings-about">
          <span className="settings-about-mark"><Moon size={15} /></span>
          <div>
            <h3>DocuMind</h3>
            <p>AI workspace for your documents and ideas.</p>
          </div>
        </section>

        <p className="settings-storage-note">Preferences are saved in this browser.</p>
        {error && <p className="settings-error" role="alert">{error}</p>}
      </section>
    </div>
  );
};

export default SettingsDialog;
