// Versioned metadata for the existing GenUI renderer, not an execution registry.
// Keep the server surface contract mirror in sync; full-repo CI checks parity.
export const WIDGET_CONTRACTS=Object.freeze([
  {
    "id": "scientific_view",
    "versions": [
      7
    ],
    "placement": "inline_panel",
    "state": "conversation_revision",
    "source": "generated",
    "interactions": [
      "inspect",
      "edit",
      "save",
      "reload"
    ]
  },
  {
    "id": "chart",
    "versions": [
      7
    ],
    "placement": "inline_panel",
    "state": "view_local",
    "source": "generated",
    "interactions": [
      "inspect",
      "filter"
    ]
  },
  {
    "id": "metrics",
    "versions": [
      1,
      2,
      3,
      4,
      5,
      6,
      7
    ],
    "placement": "inline_panel",
    "state": "none",
    "source": "generated",
    "interactions": [
      "inspect"
    ]
  },
  {
    "id": "bar",
    "versions": [
      1,
      2,
      3,
      4,
      5,
      6,
      7
    ],
    "placement": "inline_panel",
    "state": "none",
    "source": "generated",
    "interactions": [
      "inspect"
    ]
  },
  {
    "id": "checklist",
    "versions": [
      1,
      2,
      3,
      4,
      5,
      6,
      7
    ],
    "placement": "inline_panel",
    "state": "session_explicit",
    "source": "generated",
    "interactions": [
      "edit",
      "remember"
    ]
  },
  {
    "id": "table",
    "versions": [
      2,
      3,
      4,
      5,
      6,
      7
    ],
    "placement": "inline_panel",
    "state": "none",
    "source": "generated",
    "interactions": [
      "inspect"
    ]
  },
  {
    "id": "line",
    "versions": [
      2,
      3,
      4,
      5,
      6,
      7
    ],
    "placement": "inline_panel",
    "state": "none",
    "source": "generated",
    "interactions": [
      "inspect"
    ]
  },
  {
    "id": "donut",
    "versions": [
      2,
      3,
      4,
      5,
      6,
      7
    ],
    "placement": "inline_panel",
    "state": "none",
    "source": "generated",
    "interactions": [
      "inspect"
    ]
  },
  {
    "id": "timeline",
    "versions": [
      2,
      3,
      4,
      5,
      6,
      7
    ],
    "placement": "inline_panel",
    "state": "none",
    "source": "generated",
    "interactions": [
      "inspect"
    ]
  },
  {
    "id": "cards",
    "versions": [
      2,
      3,
      4,
      5,
      6,
      7
    ],
    "placement": "inline_panel",
    "state": "none",
    "source": "generated",
    "interactions": [
      "inspect"
    ]
  },
  {
    "id": "accordion",
    "versions": [
      2,
      3,
      4,
      5,
      6,
      7
    ],
    "placement": "inline_panel",
    "state": "none",
    "source": "generated",
    "interactions": [
      "inspect"
    ]
  },
  {
    "id": "form",
    "versions": [
      2,
      3,
      4,
      5,
      6,
      7
    ],
    "placement": "inline_panel",
    "state": "session_explicit",
    "source": "generated",
    "interactions": [
      "edit",
      "reset",
      "remember"
    ]
  },
  {
    "id": "calculator",
    "versions": [
      2,
      3,
      4,
      5,
      6,
      7
    ],
    "placement": "inline_panel",
    "state": "session_explicit",
    "source": "generated",
    "interactions": [
      "edit",
      "reset",
      "remember"
    ]
  },
  {
    "id": "layout",
    "versions": [
      2,
      3,
      4,
      5,
      6,
      7
    ],
    "placement": "inline_panel",
    "state": "children",
    "source": "generated",
    "interactions": [
      "inspect"
    ]
  },
  {
    "id": "reply_form",
    "versions": [
      3
    ],
    "placement": "inline_only",
    "state": "user_reviewed_draft",
    "source": "generated",
    "interactions": [
      "edit",
      "stage_reply"
    ]
  },
  {
    "id": "reply_choices",
    "versions": [
      3
    ],
    "placement": "inline_only",
    "state": "user_reviewed_draft",
    "source": "generated",
    "interactions": [
      "edit",
      "stage_reply"
    ]
  },
  {
    "id": "reply_checklist",
    "versions": [
      3
    ],
    "placement": "inline_only",
    "state": "user_reviewed_draft",
    "source": "generated",
    "interactions": [
      "edit",
      "stage_reply"
    ]
  },
  {
    "id": "live_records",
    "versions": [
      4
    ],
    "placement": "inline_panel",
    "state": "view_local",
    "source": "authenticated_source",
    "interactions": [
      "load",
      "refresh"
    ]
  },
  {
    "id": "action_review",
    "versions": [
      5
    ],
    "placement": "inline_only",
    "state": "host_review",
    "source": "backend_action",
    "interactions": [
      "review"
    ]
  },
  {
    "id": "execution_records",
    "versions": [
      6
    ],
    "placement": "inline_panel",
    "state": "none",
    "source": "recorded_execution",
    "interactions": [
      "inspect"
    ]
  },
  {
    "id": "tabs",
    "versions": [
      7
    ],
    "placement": "inline_panel",
    "state": "children",
    "source": "generated",
    "interactions": [
      "select_tab"
    ]
  },
  {
    "id": "data_grid",
    "versions": [
      7
    ],
    "placement": "inline_panel",
    "state": "view_local",
    "source": "generated",
    "interactions": [
      "filter",
      "sort"
    ]
  },
  {
    "id": "multi_line",
    "versions": [
      7
    ],
    "placement": "inline_panel",
    "state": "none",
    "source": "generated",
    "interactions": [
      "inspect"
    ]
  },
  {
    "id": "text",
    "versions": [
      7
    ],
    "placement": "inline_panel",
    "state": "none",
    "source": "generated",
    "interactions": [
      "inspect"
    ]
  },
  {
    "id": "scatter",
    "versions": [
      7
    ],
    "placement": "inline_panel",
    "state": "none",
    "source": "generated",
    "interactions": [
      "inspect"
    ]
  },
  {
    "id": "progress",
    "versions": [
      7
    ],
    "placement": "inline_panel",
    "state": "none",
    "source": "generated",
    "interactions": [
      "inspect"
    ]
  },
  {
    "id": "artifact_preview",
    "versions": [
      7
    ],
    "placement": "inline_panel",
    "state": "artifact_revision",
    "source": "recorded_artifact",
    "interactions": [
      "inspect",
      "open_supported_editor"
    ]
  },
  {
    "id": "app_result",
    "versions": [
      7
    ],
    "placement": "inline_panel",
    "state": "provider_owned",
    "source": "recorded_mcp_result",
    "interactions": [
      "inspect",
      "open_reviewed_view"
    ]
  },
  {
    "id": "native_mcp_tool",
    "versions": [
      7
    ],
    "placement": "inline_panel",
    "state": "view_local",
    "source": "authenticated_source",
    "interactions": [
      "inspect",
      "edit",
      "load",
      "review"
    ]
  },
  {
    "id": "budget_workspace",
    "versions": [
      7
    ],
    "placement": "inline_panel",
    "state": "conversation_revision",
    "source": "generated",
    "interactions": [
      "edit",
      "add_row",
      "remove_row",
      "compare",
      "preview",
      "save",
      "reload"
    ]
  },
  {
    "id": "workspace_sheet",
    "versions": [
      7
    ],
    "placement": "inline_panel",
    "state": "conversation_revision",
    "source": "recorded_dataset",
    "interactions": [
      "edit",
      "save",
      "reload"
    ]
  },
  {
    "id": "workspace_object",
    "versions": [
      7
    ],
    "placement": "inline_panel",
    "state": "conversation_revision",
    "source": "saved_object",
    "interactions": [
      "edit",
      "save",
      "reload"
    ]
  },
  {
    "id": "appearance_editor",
    "versions": [
      7
    ],
    "placement": "inline_only",
    "state": "account_revision",
    "source": "authenticated_account",
    "interactions": [
      "edit",
      "save"
    ]
  },
  {
    "id": "workspace_layout",
    "versions": [
      7
    ],
    "placement": "composition",
    "state": "conversation_or_project_revision",
    "source": "recorded_layout",
    "interactions": [
      "preview",
      "arrange",
      "save"
    ]
  },
  {
    "id": "workspace_layout_auto",
    "versions": [
      7
    ],
    "placement": "composition",
    "state": "conversation_or_project_revision",
    "source": "recorded_layout",
    "interactions": [
      "preview",
      "arrange",
      "save"
    ]
  },
  {
    "id": "workspace_layout_rearrange",
    "versions": [
      7
    ],
    "placement": "composition",
    "state": "conversation_or_project_revision",
    "source": "recorded_layout",
    "interactions": [
      "preview",
      "arrange",
      "save"
    ]
  },
  {
    "id": "workspace_application",
    "versions": [
      7
    ],
    "placement": "composition",
    "state": "conversation_revision",
    "source": "recorded_application",
    "interactions": [
      "preview",
      "arrange",
      "edit",
      "save"
    ]
  },
  {
    "id": "workspace_application_auto",
    "versions": [
      7
    ],
    "placement": "composition",
    "state": "conversation_revision",
    "source": "recorded_application",
    "interactions": [
      "preview",
      "arrange",
      "edit",
      "save"
    ]
  }
]);
export function widgetContract(type){return WIDGET_CONTRACTS.find(c=>c.id===type)||null;}
export function canDockWidget(data){
 const c=widgetContract(data?.type);
 if(!c||c.placement!=="inline_panel"||!c.versions.includes(data.version))return false;
 if(data.type==="layout")return Array.isArray(data.children)&&data.children.every(canDockWidget);
 if(data.type==="tabs")return Array.isArray(data.tabs)&&data.tabs.every(t=>canDockWidget(t.child));
 return true;
}
