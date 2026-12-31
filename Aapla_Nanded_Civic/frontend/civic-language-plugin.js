// Translates display text only. Form values and business data keep their source values.
import catalog from './src/i18n/strings.json' with { type: 'json' }

const normalize = text => text.trim().replace(/\s+/g, ' ')
const attributes = /^(aria-label|title|placeholder|alt|label|subtitle)$/
export default function civicLanguage({ types: t }) {
  return { visitor: {
    Program(program, state) {
      const filename = state.filename?.replaceAll('\\', '/')
      if (!filename?.endsWith('.jsx') || !filename.includes('/src/')) return
      const owners = new Map()
      const translate = program.scope.generateUidIdentifier('useUiText')
      function wrap(p, node) {
        const owner = p.findParent(q => q.isFunction() &&
          /^[A-Z]/.test(q.node.id?.name || (q.parentPath.isVariableDeclarator() ? q.parentPath.node.id.name || '' : '')))
        if (!owner) return node
        if (!owners.has(owner)) owners.set(owner, owner.scope.generateUidIdentifier('ui'))
        return t.callExpression(t.cloneNode(owners.get(owner)), [node])
      }
      function expression(p, node, dynamic = false) {
        if (t.isStringLiteral(node) && catalog[normalize(node.value)]) return wrap(p, node)
        if (t.isConditionalExpression(node)) {
          node.consequent = expression(p, node.consequent, dynamic)
          node.alternate = expression(p, node.alternate, dynamic)
        }
        if (t.isLogicalExpression(node) && node.operator === '&&') node.right = expression(p,node.right,dynamic)
        if (dynamic && ((t.isMemberExpression(node) && (['label','department','status','category','priority'].includes(node.property.name) || (node.property.name==='name' && ['department','c'].includes(node.object.name)))) ||
            (t.isIdentifier(node) && /^(title|subtitle|label|status|department|priority)$/.test(node.name)))) return wrap(p,node)
        return node
      }
      program.traverse({
        JSXElement(p) {
          const {openingElement,children}=p.node
          if (t.isJSXIdentifier(openingElement.name,{name:'option'}) &&
            !openingElement.attributes.some(a=>t.isJSXAttribute(a)&&a.name.name==='value') && children.length===1) {
            const child=children[0]
            if(t.isJSXText(child)) openingElement.attributes.push(t.jsxAttribute(t.jsxIdentifier('value'),t.stringLiteral(normalize(child.value))))
            if(t.isJSXExpressionContainer(child)&&!t.isJSXEmptyExpression(child.expression))
              openingElement.attributes.push(t.jsxAttribute(t.jsxIdentifier('value'),t.jsxExpressionContainer(t.cloneNode(child.expression,true))))
          }
        },
        JSXText(p) {
          const raw=p.node.value
          if (!catalog[normalize(raw)]) return
          const value=t.stringLiteral((/^ +\S/.test(raw)?' ':'')+normalize(raw)+(/\S +$/.test(raw)?' ':''))
          const translated=wrap(p,value)
          if(translated!==value)p.replaceWith(t.jsxExpressionContainer(translated))
        },
        JSXAttribute(p) {
          const {name,value}=p.node
          if(!attributes.test(name.name)||!value) return
          if(t.isStringLiteral(value)){
            const translated=expression(p,value)
            if(translated!==value)p.node.value=t.jsxExpressionContainer(translated)
          } else if(t.isJSXExpressionContainer(value)) value.expression= t.isTemplateLiteral(value.expression) ? wrap(p,value.expression) : expression(p,value.expression)
        },
        JSXExpressionContainer(p) {
          if(p.parentPath.isJSXAttribute()) return
          p.node.expression=expression(p,p.node.expression,true)
        }
      })
      if(!owners.size)return
      program.unshiftContainer('body',t.importDeclaration([t.importSpecifier(translate,t.identifier('useUiText'))],t.stringLiteral('/src/i18n/language.js')))
      for(const [owner,fn] of owners){
        if(!t.isBlockStatement(owner.node.body))owner.node.body=t.blockStatement([t.returnStatement(owner.node.body)])
        owner.get('body').unshiftContainer('body',t.variableDeclaration('const',[t.variableDeclarator(fn,t.callExpression(t.cloneNode(translate),[]))]))
      }
    }
  } }
}
