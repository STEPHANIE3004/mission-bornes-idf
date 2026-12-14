#!/usr/bin/env bash
# Gestion de la branche "donnees-collecte", qui ne contient que les données collectées.
#
#   recuperer DOSSIER         : clone la branche (profondeur 1) dans DOSSIER, ou la crée vide
#   publier DOSSIER MESSAGE   : remplace la branche par un commit unique sans parent
#
# La branche n'a jamais qu'un seul commit : réécrire 48 fois par jour le fichier du jour
# ne laisse pas d'anciennes versions dans l'historique, le dépôt reste léger.
set -euo pipefail

BRANCHE="${BRANCHE_DONNEES:-donnees-collecte}"
DEPOT="${DEPOT_DONNEES:-https://x-access-token:${GITHUB_TOKEN:-}@github.com/${GITHUB_REPOSITORY:-}.git}"  # surchargeable pour les tests
action="$1"
dossier="$2"

case "$action" in
  recuperer)
    if git ls-remote --exit-code --heads "$DEPOT" "$BRANCHE" > /dev/null; then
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
    cd "$dossier"
    git config user.name "github-actions[bot]"
    git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
    git add -A
    arbre=$(git write-tree)
    if git rev-parse --verify --quiet HEAD > /dev/null \
        && [ "$arbre" = "$(git rev-parse 'HEAD^{tree}')" ]; then
      echo "Aucun changement à publier."
      exit 0
    fi
    commit=$(git commit-tree "$arbre" -m "$message")
    git push --quiet --force origin "$commit:refs/heads/$BRANCHE"
    echo "Branche $BRANCHE publiée ($(du -sh --exclude=.git . | cut -f1))."
    ;;
  *)
    echo "Action inconnue : $action" >&2
    exit 1
    ;;
esac
