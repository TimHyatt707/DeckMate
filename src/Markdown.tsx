import { memo } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import hljs from "highlight.js/lib/core";
import bash from "highlight.js/lib/languages/bash";
import ini from "highlight.js/lib/languages/ini";
import json from "highlight.js/lib/languages/json";
import python from "highlight.js/lib/languages/python";
import xml from "highlight.js/lib/languages/xml";
import diff from "highlight.js/lib/languages/diff";

hljs.registerLanguage("bash", bash);
hljs.registerLanguage("ini", ini);
hljs.registerLanguage("json", json);
hljs.registerLanguage("python", python);
hljs.registerLanguage("xml", xml);
hljs.registerLanguage("diff", diff);

export const MessageText = memo(function MessageText({ text }: { text: string }) {
  return (
    <Markdown
      remarkPlugins={[remarkGfm]}
      skipHtml
      disallowedElements={["img"]}
      components={{
        a: ({ children }) => <span className="dm-link">{children}</span>,
        code: ({ className, children }) => {
          const language = className?.match(/^language-([\w+-]+)$/)?.[1];
          if (!language || !hljs.getLanguage(language) || typeof children !== "string" || children.length > 12000) {
            return <code>{children}</code>;
          }
          const rendered = hljs.highlight(children, { language, ignoreIllegals: true }).value;
          return <code dangerouslySetInnerHTML={{ __html: rendered }} />;
        },
      }}
    >
      {text}
    </Markdown>
  );
});
