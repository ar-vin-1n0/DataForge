# Studio permissions

The backend computes the effective grants using the existing membership and archive policy. Each request is authorized independently of the controls shown in the browser.

| Workspace role | Studio capabilities |
| --- | --- |
| Viewer | Read datasets, download accessible data, inspect history, save personal views and favorites |
| Contributor | Viewer capabilities, create datasets, import and run an authorized pipeline |
| Editor | Contributor capabilities, edit records and schema, validate, transform, submit reviews and design pipelines |
| Admin | Editor capabilities, manage workspace members and connectors, approve another user's review, publish, manage keys and subscriptions, view workspace audit and usage |

A workspace invitation requires membership in its organization. Organization owners and admins can invite organization members. Owners have additional grants for administration and ownership transfer. Inactive tenants and users lose access. Archived workspaces retain the read grants defined by the backend.
