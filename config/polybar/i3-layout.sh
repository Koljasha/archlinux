#!/usr/bin/env bash
# Report the focused i3 container's layout: split icon vs tabbed/stacked icon.
# During a cascade (all windows floating) the stored layout from W-w wins;
# fallback to the i3 tree query, then to split on errors or an empty workspace.

layout=$("$HOME/.config/scripts/wm-floating.sh" layout i3 state 2>/dev/null) || layout=''
if [[ -z $layout ]]; then
    layout=$(i3-msg -t get_tree 2>/dev/null | jq -r '
        . as $tree
        | [ paths(scalars) as $p | select(getpath($p) == true and $p[-1] == "focused") | $p ]
        | max_by(length) as $p
        | if $p == null or ($p | length) < 4 then "splith"
          elif ($p | any(. == "floating_nodes")) then "splith"
          else ($tree | getpath($p[0:-3]) | .layout // "splith")
          end
    ' 2>/dev/null)
fi

case "$layout" in
tabbed | stacked) printf '\357\203\211' ;; # 
*) printf '\357\203\233' ;;                # 
esac
