#!/usr/bin/env bash
# Create a root personal access token on local GitLab and write .adlc/local-gitlab.env:
#   ADLC_GITLAB_URL=http://localhost:8929
#   ADLC_GITLAB_TOKEN=<token>
# Idempotent: keeps the existing token when it still authenticates (GET /api/v4/user).
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
COMPOSE_FILE="$ROOT/local-gitlab/compose.yml"
URL=http://localhost:8929
ENV_DIR="$ROOT/.adlc"
ENV_FILE="$ENV_DIR/local-gitlab.env"
TOKEN_NAME=adlc-local

token_works() {
  [[ -n $1 ]] || return 1
  [[ $(curl -s -o /dev/null -m 10 -w '%{http_code}' -H "PRIVATE-TOKEN: $1" "$URL/api/v4/user") == 200 ]]
}

if [[ $(curl -s -o /dev/null -m 10 -w '%{http_code}' "$URL/users/sign_in" || true) != 200 ]]; then
  echo "GitLab is not answering at $URL: run local-gitlab/up.sh first." >&2
  exit 1
fi

if [[ -f $ENV_FILE ]]; then
  existing=$(sed -n 's/^ADLC_GITLAB_TOKEN=//p' "$ENV_FILE" | tail -n 1)
  if token_works "$existing"; then
    echo "Token in ${ENV_FILE#"$ROOT"/} still works; keeping it."
    exit 0
  fi
  echo "Token in ${ENV_FILE#"$ROOT"/} missing or rejected; creating a new one."
fi

token="glpat-$(openssl rand -hex 20)"

# Revokes earlier tokens of the same name, then registers the known value.
# organization_id is set only on GitLab versions whose tokens carry one.
ruby=$(cat <<'RUBY'
user = User.find_by_username!('root')
user.personal_access_tokens.where(name: ENV.fetch('ADLC_TOKEN_NAME')).each { |t| t.revoke! unless t.revoked? }
attrs = {
  name: ENV.fetch('ADLC_TOKEN_NAME'),
  scopes: %w[api read_repository write_repository create_runner],
  expires_at: 360.days.from_now.to_date
}
if PersonalAccessToken.column_names.include?('organization_id')
  org = user.try(:organization) || user.try(:organizations)&.first || Organizations::Organization.first
  attrs[:organization_id] = org.id
end
token = user.personal_access_tokens.build(attrs)
token.set_token(ENV.fetch('ADLC_NEW_TOKEN'))
token.save!
puts "created personal access token #{token.name} (id #{token.id}, expires #{token.expires_at})"
RUBY
)

echo "Creating root personal access token via gitlab-rails runner (takes about a minute)"
docker compose -f "$COMPOSE_FILE" exec -T \
  -e ADLC_NEW_TOKEN="$token" -e ADLC_TOKEN_NAME="$TOKEN_NAME" \
  gitlab gitlab-rails runner "$ruby"

if ! token_works "$token"; then
  echo "New token was not accepted by $URL/api/v4/user." >&2
  exit 1
fi

mkdir -p "$ENV_DIR"
# Secrets live here: keep the directory out of git regardless of the repo's .gitignore.
[[ -f $ENV_DIR/.gitignore ]] || printf '*\n' > "$ENV_DIR/.gitignore"

# Keep other keys (for example ADLC_PROJECT from project.sh); replace URL and token.
tmp=$(mktemp)
{
  if [[ -f $ENV_FILE ]]; then grep -v -e '^ADLC_GITLAB_URL=' -e '^ADLC_GITLAB_TOKEN=' "$ENV_FILE" || true; fi
  echo "ADLC_GITLAB_URL=$URL"
  echo "ADLC_GITLAB_TOKEN=$token"
} > "$tmp"
mv "$tmp" "$ENV_FILE"
chmod 600 "$ENV_FILE"
echo "Wrote ${ENV_FILE#"$ROOT"/}"
