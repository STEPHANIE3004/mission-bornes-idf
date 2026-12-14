#!/usr/bin/env bash
# Gestion de la branche "donnees-collecte", qui ne contient que les données collectées.
#
#   recuperer DOSSIER         : clone la branche (profondeur 1) dans DOSSIER, ou la crée vide
#   publier DOSSIER MESSAGE   : vérifie, puis remplace la branche par un commit unique sans parent
#
# La branche n'a jamais qu'un seul commit : réécrire 48 fois par jour le fichier du jour
# ne laisse pas d'anciennes versions dans l'historique, le dépôt reste léger.
#
# Garde-fous avant chaque envoi :
#   1. on reclone ce qui est sur GitHub et on vérifie qu'aucun fichier ni aucune ligne
#      de collecte ne disparaît (python -m bornes_idf.verification) ;
#   2. l'envoi est refusé si la branche a bougé depuis cette vérification (--force-with-lease).
set -euo pipefail

BRANCHE="${BRANCHE_DONNEES:-donnees-collecte}"
DEPOT="${DEPOT_DONNEES:-https://x-access-token:${GITHUB_TOKEN:-}@github.com/${GITHUB_REPOSITORY:-}.git}"  # surchargeable pour les tests
PYTHON="${PYTHON:-python}"
action="$1"
dossier="$2"

# Commit actuel de la branche sur GitHub ; vide si elle n'existe pas ; échec si GitHub ne répond pas.
commit_distant() {
  local sortie code=0
  sortie=$(git ls-remote --exit-code --heads "$DEPOT" "$BRANCHE") || code=$?
  if [ "$code" -eq 0 ]; then
    echo "${sortie%%[[:space:]]*}"
  elif [ "$code" -ne 2 ]; then
    echo "Impossible d'interroger le dépôt (code $code) : arrêt par prudence." >&2
    return 1
  fi
}

case "$action" in
  recuperer)
    distant=$(commit_distant)
    if [ -n "$distant" ]; then
      git clone --quiet --depth 1 --branch "$BRANCHE" "$DEPOT" "$dossier"
    else
      echo "La branche $BRANCHE n'existe pas encore : création."
      mkdir -p "$dossier"
      git -C "$dossier" init --quiet -b "$BRANCHE"
      git -C "$dossier" remote add origin "$DEPOT"
    fi
    ;;
  publier)
    message="$3"
    distant=$(commit_distant)
    avant=$(mktemp -d)
    trap 'rm -rf "$avant"' EXIT
    if [ -n "$distant" ]; then
      git clone --quiet --depth 1 --branch "$BRANCHE" "$DEPOT" "$avant/contenu"
    fi
    "$PYTHON" -m bornes_idf.verification --avant "$avant/contenu" --apres "$dossier"

    cd "$dossier"
    git config user.name "github-actions[bot]"
    git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
    git add -A
    arbre=$(git write-tree)
    if [ -n "$distant" ] && [ "$arbre" = "$(git rev-parse "$distant^{tree}" 2> /dev/null || true)" ]; then
      echo "Aucun changement à publier."
      exit 0
    fi
    commit=$(git commit-tree "$arbre" -m "$message")
    git push --quiet --force-with-lease="refs/heads/$BRANCHE:$distant" origin "$commit:refs/heads/$BRANCHE"
    echo "Branche $BRANCHE publiée ($(du -sh --exclude=.git . | cut -f1))."
    ;;
  *)
    echo "Action inconnue : $action" >&2
    exit 1
    ;;
esac
