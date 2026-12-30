#!/usr/bin/env bash
# Report the focused i3 container's layout: split icon vs tabbed/stacked icon.
# Fallback to split on errors or an empty workspace.

layout=$(i3-msg -t get_tree 2>/dev/null | jq -r '
    . as $tree
    | [ paths(scalars) as $p | select(getpath($p) == true and $p[-1] == "focused") | $p ]
    | max_by(length) as $p
    | if $p == null or ($p | length) < 4 then "splith"
      elif ($p | any(. == "floating_nodes")) then "splith"
      else ($tree | getpath($p[0:-3]) | .layout // "splith")
      end
' 2>/dev/null)

case "$layout" in
tabbed | stacked) printf '\357\203\211' ;; # 
*) printf '\357\203\233' ;;                # 
esac
